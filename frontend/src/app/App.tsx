import { AppRouter } from "./router";
import { Providers } from "./providers";
import { AppShell } from "../shared/components/AppShell";

export function App() {
  return (
    <Providers>
      <AppShell>
        <AppRouter />
      </AppShell>
    </Providers>
  );
}
