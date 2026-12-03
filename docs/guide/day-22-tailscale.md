# Day 22: a private network for your devices

Week 4 · planned Sun 6 Dec

**Why today matters.** Everything so far only works on the Omen itself. Today your phone and the Redmi 8 can reach the dashboard and the API from anywhere, on mobile data or college Wi-Fi, without anything being open to the internet.

## Learn first

- **Why not just open a port?** Your home router hides the laptop from the internet, and opening a port to it would expose your memory to anyone who finds it. Tailscale avoids that.
- **Tailscale builds a private network ("tailnet") between devices logged into your account.** Each device gets a private address and a name like `omen.your-tailnet.ts.net`. Only your devices can reach those names.
- **`tailscale serve`** publishes a local service to your tailnet only, with a real HTTPS certificate. Your services keep listening on `127.0.0.1`, and Tailscale forwards tailnet traffic to them. Nothing changes in your code.
- **HTTPS** encrypts traffic between your phone and the laptop. Tailscale already encrypts it, but browsers and apps behave better with HTTPS.
- **The dashboard key can see everything.** That's fine on a tailnet where every device is yours. It's also why you should never share your tailnet with anyone.
- Read the Tailscale docs pages on [installing on Linux](https://tailscale.com/kb/1031/install-linux) and [serve](https://tailscale.com/kb/1312/serve).

## Do it

1. Install on the Omen and log in:

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up            # opens a login link; use the account you'll use on your phones
tailscale status             # lists devices on your tailnet
```

2. In the Tailscale admin console in a browser, open **DNS** and turn on **MagicDNS** and **HTTPS certificates**. Note your tailnet name.

3. Rename the laptop to something short, like `omen`, in the admin console's **Machines** page.

4. Publish the dashboard on port 443 and the API on 8443, tailnet only:

```bash
sudo tailscale serve --bg 3000
sudo tailscale serve --bg --https=8443 8765
tailscale serve status
```

The command syntax has changed between Tailscale versions. If these fail, run `tailscale serve --help` and match its examples. The goal is the same: HTTPS 443 → `localhost:3000`, HTTPS 8443 → `localhost:8765`.

5. Install the Tailscale app on your phone and on the Redmi 8, and log in with the same account. Each should appear in `tailscale status`.

6. On your phone's browser, open `https://omen.<your-tailnet>.ts.net`. The Digest page should load. Use the browser menu's **Add to Home screen** so it opens like an app.

7. Test the API from the phone's browser: `https://omen.<your-tailnet>.ts.net:8443/health`.

## Check it worked

- On mobile data (Wi-Fi off), the dashboard opens on your phone.
- From a device **not** on your tailnet, the same address does not load at all.
- `ss -ltnp | grep -E '3000|8765'` still shows both services on `127.0.0.1` only.

## If it breaks

- **Certificate warning or "HTTPS not enabled".** Step 2 isn't done, or needs a few minutes to take effect.
- **The page loads, but data doesn't.** The dashboard still calls `ctxd` at `localhost:8765` from the server, which is correct. Check `ctx-dashboard` is running: `systemctl --user status ctx-dashboard`.
- **"Invalid host header" or 421 from `/mcp` over the tailnet.** Newer MCP SDK versions reject unfamiliar host names to block a class of attacks. Find "transport security" or "allowed hosts" in the SDK README and add your `ts.net` name.

## Commit and log

There's little code today. Add a `docs/remote-access.md` with the exact commands you ran, and commit. Log question: why is `tailscale serve` safer than binding `ctxd` to `0.0.0.0`?
