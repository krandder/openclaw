import { Navigate, Route, Routes } from "react-router";
import Layout from "@/components/Layout";
import Overview from "@/pages/Overview";
import TaskList from "@/pages/TaskList";
import TaskDetail from "@/pages/TaskDetail";
import Live from "@/pages/Live";
import Sessions from "@/pages/Sessions";
import SessionView from "@/pages/SessionView";
import Incidents from "@/pages/Incidents";
import Models from "@/pages/Models";
import Comms from "@/pages/Comms";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Overview />} />
        <Route path="tasks" element={<TaskList />} />
        <Route path="tasks/:id" element={<TaskDetail />} />
        <Route path="live" element={<Live />} />
        <Route path="sessions" element={<Sessions />} />
        <Route path="sessions/:agentId/:sessionId" element={<SessionView />} />
        <Route path="incidents" element={<Incidents />} />
        <Route path="models" element={<Models />} />
        <Route path="comms" element={<Comms />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
