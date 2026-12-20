# Allocation management: manual verification cases

Run only in an authorized isolated frontend and backend environment with synthetic data.
These cases are authored, not executed.

1. Sign in with each available test role and check a tenant-owned examination room. Select
   “Correct allocation” and “Cancel allocation”. Both show that the approved evidence workflow
   is required, and both submit buttons remain disabled, regardless of capability state.
2. Attempt form submission with Enter and with a stale or manipulated capability response.
   No correction/cancellation request should be sent; the unavailable message is displayed.
   Independently verify direct API requests are rejected by the server guard.
3. Switch to a permitted unrelated operation and verify its controls remain available under
   the same existing capability and permission rules. Verify preview and confirmation separately.
4. Change the room scope and simulate a capability request failure. The unavailable message and
   disabled correction/cancellation controls remain accurate without exposing another tenant's data.