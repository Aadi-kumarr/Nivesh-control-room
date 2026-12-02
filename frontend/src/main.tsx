import { StrictMode, Suspense, lazy } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { DataProvider } from "./DataContext";
import { Dashboard } from "./pages/Dashboard";
import "./styles.css";

// Loaded when you first open an asset class or an instrument.
const AssetClass = lazy(() => import("./pages/AssetClass").then((m) => ({ default: m.AssetClass })));
const InstrumentPage = lazy(() => import("./pages/InstrumentPage").then((m) => ({ default: m.InstrumentPage })));

createRoot(document.getElementById("root") as HTMLElement).render(
  <StrictMode>
    <BrowserRouter basename={import.meta.env.BASE_URL.replace(/\/$/, "")}>
      <DataProvider>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<Dashboard />} />
            <Route path="asset/:id" element={<Suspense fallback={<p className="muted">Loading…</p>}><AssetClass /></Suspense>} />
            <Route path="instrument/:id" element={<Suspense fallback={<p className="muted">Loading…</p>}><InstrumentPage /></Suspense>} />
            <Route path="*" element={<p className="muted">Page not found.</p>} />
          </Route>
        </Routes>
      </DataProvider>
    </BrowserRouter>
  </StrictMode>,
);
