# Payments

A charge is created during checkout and confirmed later by a webhook from the provider.
Amounts are stored in minor units, such as cents, to avoid rounding errors.

Refunds can be partial. The sum of all refunds never exceeds the captured amount.
Webhooks are signed; unsigned or replayed events are rejected.
