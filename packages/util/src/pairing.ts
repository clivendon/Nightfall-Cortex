// Only HTTPS links can open the remote browser from a normal phone camera.
// Keep local links usable on this computer and the app's multi-address LAN format.
export function pairingLinks(urls: readonly string[], code: string) {
  const links: string[] = []
  const lan: string[] = []
  let phone: string | undefined
  let local: string | undefined
  for (const origin of urls) {
    const url = URL.parse(origin)
    if (!url || url.username || url.password || !["http:", "https:"].includes(url.protocol)) continue
    const host = url.hostname.replace(/\.$/, "")
    if (host === "0.0.0.0" || host === "[::]") continue
    const link = new URL(`/auth/connect/${encodeURIComponent(code)}`, url)
    links.push(link.href)
    if (host === "localhost" || host.endsWith(".localhost") || host.startsWith("127.") || host === "[::1]") {
      if (url.protocol === "http:" && !local) {
        link.hostname = "localhost"
        local = link.href
      }
      continue
    }
    if (url.protocol === "https:") phone ??= link.href
    else lan.push(origin)
  }
  const qr = phone ?? (lan.length > 0 ? JSON.stringify({ code, urls: lan }) : undefined)
  return { links, local: local && !links.includes(local) ? local : undefined, phone, qr }
}

export function communityCommand(windows: boolean) {
  return windows ? ".\\larpcode-community.exe" : "~/.local/bin/larpcode-community"
}
