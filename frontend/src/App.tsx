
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
import MovementNavigationPage from "./pages/MovementNavigationPage";
import ReplanPage from "./pages/ReplanPage";
import CompletionPage from "./pages/CompletionPage";
import SharePage from "./pages/SharePage";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>

        {/* 01 ホーム画面 */}
        <Route
          path="/"
          element={<HomePage />}
        />

        {/* 02 撮影条件設定 */}
        <Route
          path="/search"
          element={<SearchConditionPage />}
        />

        {/* 03 計算中画面 */}
        <Route
          path="/calculating"
          element={<CalculatingPage />}
        />

        {/* 04 プラン一覧 */}
        <Route
          path="/plans"
          element={<PlanListPage />}
        />

        {/* 05 プラン詳細 */}
        <Route
          path="/plans/:planId"
          element={<PlanDetailPage />}
        />

        {/* 06 移動専用ナビゲーション */}
        <Route
          path="/movement/:planId"
          element={<MovementNavigationPage />}
        />

        {/* 07 撮影専用ガイド */}
        <Route
          path="/navigation/:planId"
          element={<NavigationPage />}
        />

        {/* 08 再計算画面 */}
        <Route
          path="/replan/:planId"
          element={<ReplanPage />}
        />

        {/* 09 撮影完了画面 */}
        <Route
          path="/completion"
          element={<CompletionPage />}
        />

        {/* 10 SNS投稿画像編集画面 */}
        <Route
          path="/share"
          element={<SharePage />}
        />

      </Routes>
    </BrowserRouter>
  );
}
