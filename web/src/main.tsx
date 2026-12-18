import "@fontsource-variable/fraunces/soft.css";
import "@fontsource-variable/geist";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { Gallery } from "./dev/Gallery";
import { connect } from "./live/store";
import "./styles/tokens.css";
import "./styles/world.css";
import "./styles/app.css";
import "./styles/dost.css";

const gallery = import.meta.env.DEV && location.search.includes("gallery");
connect();
createRoot(document.getElementById("root")!).render(gallery ? <Gallery /> : <App />);
