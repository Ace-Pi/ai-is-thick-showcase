import { Route, Routes } from "react-router-dom";

import { AppShell } from "./components/AppShell";
import { DashboardPage } from "./pages/DashboardPage";
import { ContentStudioPage } from "./pages/ContentStudioPage";
import { ContentLibraryPage } from "./pages/ContentLibraryPage";
import { AssetsPage } from "./pages/AssetsPage";
import { VisualStudioPage } from "./pages/VisualStudioPage";
import { LessonDetailPage } from "./pages/LessonDetailPage";
import { LessonsPage } from "./pages/LessonsPage";
import { PlaceholderPage } from "./pages/PlaceholderPage";
import { FinalPackagePage } from "./pages/FinalPackagePage";
import { SeriesPage } from "./pages/SeriesPage";
import { SettingsPage } from "./pages/SettingsPage";
import { ExperiencesPage } from "./pages/ExperiencesPage";
import { ExperienceDetailPage } from "./pages/ExperienceDetailPage";
import { ExperienceStudioPage } from "./pages/ExperienceStudioPage";
import { ExperienceStudioChooserPage } from "./pages/ExperienceStudioChooserPage";
import { ContentPlannerPage } from "./pages/ContentPlannerPage";

export function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<DashboardPage />} />
        <Route path="lessons" element={<LessonsPage />} />
        <Route path="experiences" element={<ExperiencesPage />} />
        <Route path="experiences/:experienceId" element={<ExperienceDetailPage />} />
        <Route path="experiences/:experienceId/studio" element={<ExperienceStudioPage />} />
        <Route path="experience-studio" element={<ExperienceStudioChooserPage />} />
        <Route path="content-planner" element={<ContentPlannerPage />} />
        <Route path="lessons/:lessonId" element={<LessonDetailPage />} />
        <Route path="series" element={<SeriesPage />} />
        <Route path="content-studio" element={<ContentStudioPage />} />
        <Route path="visual-studio" element={<VisualStudioPage />} />
        <Route path="assets" element={<AssetsPage />} />
        <Route path="final-package" element={<FinalPackagePage />} />
        <Route path="library" element={<ContentLibraryPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<PlaceholderPage title="Not found" milestone="404" description="That route does not exist." />} />
      </Route>
    </Routes>
  );
}
