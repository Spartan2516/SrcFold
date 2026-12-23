import { useState } from "react";
import { ApiError, request } from "../api/client";
import { formatMoney } from "../utils/format";

type Props = { token: string; orderId: number; totalMinor: number };

export function CheckoutForm({ token, orderId, totalMinor }: Props) {
  const [message, setMessage] = useState("");

  async function submit() {
    try {
      await request("POST", "/payments", token, { order_id: orderId, source: "card" });
      setMessage("Payment received");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "Something went wrong");
    }
  }

  return (
    <section>
      <button onClick={submit}>Pay {formatMoney(totalMinor)}</button>
      <p role="status">{message}</p>
    </section>
  );
}
