import "@fontsource-variable/manrope";
import "@fontsource-variable/unbounded";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { Gallery } from "./dev/Gallery";
import { connect } from "./live/store";
import "./styles/tokens.css";
import "./styles/app.css";
import "./styles/dost.css";

const gallery = import.meta.env.DEV && location.search.includes("gallery");
connect();
createRoot(document.getElementById("root")!).render(gallery ? <Gallery /> : <App />);
