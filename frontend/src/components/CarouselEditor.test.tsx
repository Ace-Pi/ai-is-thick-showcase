import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { CarouselEditor } from "./CarouselEditor";
import type { CarouselVersion } from "../types/carousel";

afterEach(()=>{cleanup();vi.restoreAllMocks()});
const c: CarouselVersion={id:10,package_id:1,version:1,title:"My development account",carousel_type:"story",status:"draft",outline_approved_at:null,approved_at:null,exports:{},slides:Array.from({length:4},(_,i)=>({id:i+1,position:i+1,approved_at:null,content:{headline:`Slide ${i+1}`,body:"My observed account",annotation:null,slide_role:i===0?"hook":i===3?"takeaway":"context",visual_type:"statement",desired_pose_tags:[],robot_asset_id:1,template_id:1,robot_composition:{mode:"none",target:"none",side:"center",flip:false,scale:1,rotation:0,offset_x:0,offset_y:0},motif:null}}))};
const assets=[{id:1,name:"Thinking robot",type:"robot",key:"robot",category:"core",file_path:null,tags:[],approved:true,metadata_json:{},created_at:"",updated_at:""}] as const;
const templates=[{id:1,name:"Statement",key:"statement",layout_type:"statement",template_config_json:{},active:true,created_at:"",updated_at:""}];
function mount(version=c){
  const mock=vi.spyOn(globalThis,"fetch").mockImplementation(async()=>new Response(JSON.stringify(version)));
  render(<CarouselEditor item={{id:1,experience_id:1,format:"carousel",status:"drafting",outline:null,current_caption_version_id:null,current_visual_version_id:10,captions:[],posters:[],carousels:[version]}} assets={assets.map(x=>({...x,tags:[]}))} templates={templates} onChange={async()=>{}}/>);
  return mock;
}
it("edits and saves one slide without generating a full carousel",async()=>{
  const mock=mount();
  fireEvent.click(screen.getByRole("button",{name:"2. context"}));
  fireEvent.change(screen.getByLabelText("Slide headline"),{target:{value:"My revised headline"}});
  fireEvent.change(screen.getByLabelText("Slide visual layout"),{target:{value:"comparison"}});
  fireEvent.click(screen.getByRole("button",{name:"Save slide"}));
  await waitFor(()=>expect(mock).toHaveBeenCalledWith("/api/v1/experience-packages/1/carousels/10/slides/2",expect.objectContaining({method:"PATCH",body:expect.stringContaining("My revised headline")})));
  expect(mock.mock.calls.some(([url])=>String(url).endsWith("/carousels/generate"))).toBe(false);
});
it("reorders a selected slide and previews the full collection",async()=>{
  const mock=mount();
  fireEvent.click(screen.getByRole("button",{name:"2. context"}));
  fireEvent.click(screen.getByRole("button",{name:"Move slide later"}));
  await waitFor(()=>expect(mock).toHaveBeenCalledWith("/api/v1/experience-packages/1/carousels/10/order",expect.objectContaining({method:"PUT",body:'{"slide_ids":[1,3,2,4]}'})));
  fireEvent.click(screen.getByRole("button",{name:"Preview full carousel"}));
  expect(screen.getAllByRole("img",{name:/Full carousel slide/})).toHaveLength(4);
});
it("locks approved slides and exposes document exports",async()=>{
  mount({...c,status:"approved",exports:{"carousel.pdf":"/approved.pdf","slides.zip":"/approved.zip","caption.txt":"/caption.txt"}});
  expect(screen.getByLabelText("Slide headline")).toBeDisabled();
  expect(screen.getByRole("button",{name:"Save slide"})).toBeDisabled();
  expect(screen.getByRole("button",{name:"Create new draft version"})).toBeEnabled();
  expect(screen.getByRole("link",{name:"Download carousel.pdf"})).toHaveAttribute("href","/approved.pdf");
});
