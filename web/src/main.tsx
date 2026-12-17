import "@fontsource-variable/bricolage-grotesque";
import "@fontsource-variable/figtree";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { connect } from "./live/store";
import "./styles/app.css";
import "./styles/scene.css";

connect();
createRoot(document.getElementById("root")!).render(<App />);
