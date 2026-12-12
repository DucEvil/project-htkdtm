import AppRouter from "./router";
import { AuthProvider } from "./contexts/AuthContext";
import { TrackingProvider } from "./contexts/TrackingContext";

export default function App() {
  return (
    <AuthProvider>
      <TrackingProvider>
        <AppRouter />
      </TrackingProvider>
    </AuthProvider>
  );
}
