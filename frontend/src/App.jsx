import { Routes, Route } from "react-router-dom";
import Layout from "./Layout.jsx";
import IncidentsList from "./pages/IncidentsList.jsx";
import IncidentDetail from "./pages/IncidentDetail.jsx";
import Report from "./pages/Report.jsx";
import Metrics from "./pages/Metrics.jsx";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<IncidentsList />} />
        <Route path="/incidents/:id" element={<IncidentDetail />} />
        <Route path="/incidents/:id/report" element={<Report />} />
        <Route path="/metrics" element={<Metrics />} />
      </Route>
    </Routes>
  );
}
