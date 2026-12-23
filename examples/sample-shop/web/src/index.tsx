import { CheckoutForm } from "./components/CheckoutForm";
import { ProfileCard } from "./components/ProfileCard";
import { useSession } from "./session/useSession";

export function App() {
  const session = useSession();
  if (!session.token) {
    return <p>Please sign in.</p>;
  }
  return (
    <main>
      <ProfileCard token={session.token} />
      <CheckoutForm token={session.token} orderId={1} totalMinor={450} />
    </main>
  );
}
