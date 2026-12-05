import { Container } from "@cloudflare/containers";

export interface Env {
  ANIWORLD_API: DurableObjectNamespace<AniworldApiContainer>;
}

export class AniworldApiContainer extends Container {
  defaultPort = 8000;
  sleepAfter = "10m";
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    if (url.pathname === "/_cloudflare/health") {
      return Response.json({ service: "aniworld-studio-gateway", platform: "cloudflare", status: "ok" });
    }
    const container = env.ANIWORLD_API.getByName("aniworld-api");
    return container.fetch(request);
  }
};
