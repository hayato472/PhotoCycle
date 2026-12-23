
import {
  BrowserRouter,
  Routes,
  Route,
} from "react-router-dom";

import HomePage from "./pages/HomePage";
import SearchConditionPage from "./pages/SearchConditionPage";
import CalculatingPage from "./pages/CalculatingPage";
import PlanListPage from "./pages/PlanListPage";
import PlanDetailPage from "./pages/PlanDetailPage";
import NavigationPage from "./pages/NavigationPage";
import ReplanPage from "./pages/ReplanPage";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<HomePage />} />

        <Route
          path="/search"
          element={<SearchConditionPage />}
        />

        <Route
          path="/calculating"
          element={<CalculatingPage />}
        />

        <Route
          path="/plans"
          element={<PlanListPage />}
        />

        <Route
          path="/plans/:planId"
          element={<PlanDetailPage />}
        />

        <Route
          path="/navigation/:planId"
          element={<NavigationPage />}
        />

        <Route
          path="/replan/:planId"
          element={<ReplanPage />}
        />
      </Routes>
    </BrowserRouter>
  );
}
