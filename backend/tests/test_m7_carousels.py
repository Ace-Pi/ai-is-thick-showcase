from io import BytesIO
import re
import zipfile

import pytest
from httpx2 import ASGITransport, AsyncClient
from PIL import Image
from app.models.experience_carousel import ExperienceCarouselSlide
from app.services.experience_carousel_service import ExperienceCarouselService
from app.services.poster_service import PosterService
from app.models.visual import Asset, PosterTemplate
from app.schemas.carousel import SlideContent
from test_m7_experience_studio import studio, CAPTION

def outline(count=6, kind="story"):
    roles=["hook"]+["context"]*(count-2)+["takeaway"]
    return {"title":"How I bounded the storyboard","carousel_type":kind,"slides":[{"headline":f"Story beat {i+1}","body":"I used section-level calls and let code own timing.","slide_role":role,"visual_type":"statement" if i<count-1 else "takeaway","desired_pose_tags":[]} for i,role in enumerate(roles)]}

async def prepare(client, provider, count=6, kind="story"):
    e=(await client.post("/api/v1/experiences",json={"title":"Storyboard incident","what_fixed_it":"Section-level calls"})).json()
    p=(await client.post(f"/api/v1/experiences/{e['id']}/packages",json={"format":"carousel"})).json()
    base=f"/api/v1/experience-packages/{p['id']}"
    provider.outcomes=[outline(count,kind)]
    response=await client.post(base+"/carousels/generate",json={"carousel_type":kind,"slide_count":count})
    assert response.status_code==200,response.text
    return base,response.json()

@pytest.mark.anyio
async def test_slide_edits_reorder_regeneration_and_limits(studio):
    app,provider=studio
    async with AsyncClient(transport=ASGITransport(app=app),base_url="http://test") as client:
        base,c=await prepare(client,provider)
        path=base+f"/carousels/{c['id']}"
        ids=[x["id"] for x in c["slides"]]
        copy={**c["slides"][1]["content"],"headline":"My revised context"}
        edited=(await client.patch(path+f"/slides/{ids[1]}",json=copy)).json()
        assert edited["slides"][0]==c["slides"][0]
        assert edited["slides"][1]["content"]["headline"]=="My revised context"
        provider.outcomes=[{"headline":"Regenerated one slide","body":"Bounded tasks","annotation":None}]
        assert (await client.post(path+f"/slides/{ids[1]}/regenerate")).status_code==200
        assert (await client.get(path)).json()["slides"][0]["content"]==c["slides"][0]["content"]
        order=[ids[0],ids[2],ids[1],*ids[3:]]
        reordered=(await client.put(path+"/order",json={"slide_ids":order})).json()
        assert [x["id"] for x in reordered["slides"]]==order
        assert [x["position"] for x in reordered["slides"]]==list(range(1,7))
        assert (await client.put(path+"/order",json={"slide_ids":[ids[0]]*6})).status_code==409
        added=await client.post(path+"/slides",json=copy)
        assert len(added.json()["slides"])==7
        assert (await client.delete(path+f"/slides/{added.json()['slides'][-2]['id']}")).status_code==200
        for key in ids[1:3]: await client.delete(path+f"/slides/{key}")
        assert (await client.delete(path+f"/slides/{ids[0]}")).status_code==409
        assert (await client.post(path+"/outline/approve")).status_code==200
        otherbase,other=await prepare(client,provider,4)
        assert (await client.patch(otherbase+f"/carousels/{other['id']}/slides/{ids[0]}",json=copy)).status_code==404

@pytest.mark.anyio
async def test_approved_carousel_exports_ordered_pdf_zip_png_and_caption(studio):
    app,provider=studio
    async with AsyncClient(transport=ASGITransport(app=app),base_url="http://test") as client:
        base,c=await prepare(client,provider)
        path=base+f"/carousels/{c['id']}"
        assert (await client.post(path+"/export")).status_code==409
        assert (await client.post(path+"/approve")).status_code==409
        provider.outcomes=[CAPTION]
        cap=(await client.post(base+"/captions/generate")).json()["captions"][0]
        assert "Story beat" in provider.prompts[-1]
        await client.post(base+f"/captions/{cap['id']}/approve")
        await client.post(path+"/outline/approve")
        for slide in c["slides"]: assert (await client.post(path+f"/slides/{slide['id']}/approve")).status_code==200
        assert (await client.post(path+"/approve")).json()["status"]=="approved"
        assert (await client.patch(path+f"/slides/{c['slides'][0]['id']}",json=c["slides"][0]["content"])).status_code==409
        rendered=await client.post(path+"/render")
        assert rendered.status_code==200,rendered.text
        response=await client.post(path+"/export")
        assert response.status_code==200,response.text
        files=response.json()["exports"]
        pdf=(await client.get(files["carousel.pdf"])).content
        assert len(re.findall(rb"/Type /Page\b",pdf))==6
        archive=(await client.get(files["slides.zip"])).content
        with zipfile.ZipFile(BytesIO(archive)) as z:
            assert z.namelist()==[f"slide-{i:02d}.png" for i in range(1,7)]
            for name in z.namelist(): assert Image.open(BytesIO(z.read(name))).size==(1080,1350)
        assert (await client.get(files["caption.txt"])).text==CAPTION["body"]
        assert (await client.post(base+"/approve")).json()["status"]=="approved"
        assert (await client.post(path+"/export")).json()["exports"]==files
        assert (await client.get(files["carousel.pdf"])).content==pdf
        cloned=(await client.post(path+"/clone")).json()
        assert cloned["version"]==2 and cloned["exports"]=={}
        assert cloned["slides"][0]["content"]==c["slides"][0]["content"]
        assert (await client.get(path)).json()["status"]=="approved"
        assert (await client.get(files["carousel.pdf"])).content==pdf

@pytest.mark.anyio
async def test_generation_validation_and_render_failure_leave_state_intact(studio,monkeypatch):
    app,provider=studio
    async with AsyncClient(transport=ASGITransport(app=app),base_url="http://test") as client:
        base,c=await prepare(client,provider,5,"technical_breakdown")
        provider.outcomes=[{"title":"Invalid","carousel_type":"story","slides":[]}]
        assert (await client.post(base+"/carousels/generate",json={})).status_code==502
        assert len((await client.get(base)).json()["carousels"])==1
        path=base+f"/carousels/{c['id']}"
        await client.post(path+"/outline/approve")
        for row in c["slides"]: await client.post(path+f"/slides/{row['id']}/approve")
        await client.post(path+"/approve")
        provider.outcomes=[CAPTION]
        cap=(await client.post(base+"/captions/generate")).json()["captions"][0]
        await client.post(base+f"/captions/{cap['id']}/approve")
        def fail(*args,**kwargs): raise OSError("Disk unavailable")
        monkeypatch.setattr(ExperienceCarouselService,"render_slide",fail)
        assert (await client.post(path+"/export")).status_code==409
        assert (await client.get(path)).json()["exports"]=={}

@pytest.mark.parametrize("layout",["statement","diagram","process","comparison","evidence","takeaway"])
def test_carousel_layouts_fit_long_headlines_and_keep_dimensions(studio,tmp_path,layout):
    app,_=studio
    with app.state.db.session() as session:
        asset=session.get(Asset,1); template=session.get(PosterTemplate,1)
        value=SlideContent(headline="How I bounded the storyboard task and kept the creative work inside a verifiable timing window",body="Original approach: one large call.\nRevised approach: section-level calls.",annotation="A bounded creative task",slide_role="context",visual_type=layout,robot_asset_id=asset.id,template_id=template.id)
        path=PosterService(app.state.config).render_carousel_slide(content=value,asset=asset,template=template,position=2,count=6,output_path=tmp_path/f"{layout}.png")
        with Image.open(path) as image: assert image.size==(1080,1350)
        value.headline="X"*160
        with pytest.raises(ValueError,match="safe area"):
            PosterService(app.state.config).render_carousel_slide(content=value,asset=asset,template=template,position=2,count=6,output_path=tmp_path/"overflow.png")
