import { LineNav } from "./components/LineNav";
import { Ask } from "./pages/Ask";
import { Compare } from "./pages/Compare";
import { Journey } from "./pages/Journey";
import { League } from "./pages/League";
import { Pulse } from "./pages/Pulse";
import { RouteCard } from "./pages/RouteCard";
import { Status } from "./pages/Status";
import { useRoute } from "./router";

export default function App() {
  const route = useRoute();
  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <div className="topbar">
        <a href="#/pulse" className="wordmark" aria-label="Running Late home">Running Late</a>
        <LineNav current={route.page} />
      </div>
      <main id="main">
        {route.page === "pulse" && <Pulse />}
        {route.page === "journey" && <Journey from={route.from} to={route.to} day={route.day} by={route.by} />}
        {route.page === "league" && <League />}
        {route.page === "route" && <RouteCard city={route.city} routeId={route.routeId} />}
        {route.page === "compare" && <Compare />}
        {route.page === "ask" && <Ask />}
        {route.page === "status" && <Status />}
      </main>
      <footer>
        <p>Data: Adelaide Metro (Department for Infrastructure and Transport SA, CC BY), Transport for NSW (CC BY 4.0),
          Department of Transport and Planning Victoria (CC BY 4.0). Map © OpenStreetMap contributors.</p>
        <p>An independent project by <a href="https://ayushsahane.vercel.app">Ayush Sahane</a>, not affiliated with any
          transport agency. <a href="https://github.com/ayushsahane/running-late">Source code</a>.</p>
      </footer>
    </>
  );
}
