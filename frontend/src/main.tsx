import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./styles/global.css";

// StrictMode giúp phát hiện lỗi vòng đời khi phát triển; effect phải dọn request/timer khi tháo.
ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
