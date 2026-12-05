import { DurableObject } from "cloudflare:workers";

interface Env {
  ANIWORLD_API: DurableObjectNamespace<AniworldApiContainer>;
}

const INACTIVITY_TIMEOUT_MS = 10 * 60 * 1000;

export class AniworldApiContainer extends DurableObject<Env> {
  private starting: Promise<void> | undefined;

  constructor(ctx: DurableObjectState, env: Env) {
    super(ctx, env);
    const container = ctx.container!;
    if (container.running) {
      void ctx.blockConcurrencyWhile(() =>
        container.setInactivityTimeout(INACTIVITY_TIMEOUT_MS)
      );
    }
  }

  async fetch(request: Request): Promise<Response> {
    this.starting ??= this.startAndWaitForPort().finally(() => {
      this.starting = undefined;
    });
    await this.starting;

    const url = new URL(request.url);
    url.protocol = "http:";
    url.host = "container";
    const forwarded = new Request(url, request);
    forwarded.headers.delete("host");
    return this.ctx.container!.getTcpPort(8000).fetch(forwarded);
  }

  private async startAndWaitForPort(): Promise<void> {
    const container = this.ctx.container!;
    if (!container.running) {
      container.start({
        image: container.images.base,
        instance: "lite",
        enableInternet: true
      });
    }
    await container.setInactivityTimeout(INACTIVITY_TIMEOUT_MS);

    const port = container.getTcpPort(8000);
    let lastError: unknown;
    for (let attempt = 0; attempt < 100; attempt++) {
      try {
        const response = await port.fetch("http://container/health", {
          signal: AbortSignal.timeout(1000)
        });
        await response.body?.cancel();
        if (response.ok) return;
        throw new Error(`Health check returned ${response.status}`);
      } catch (error) {
        lastError = error;
        await scheduler.wait(200);
      }
    }
    throw new Error("ANIWORLD API container did not become ready on port 8000", {
      cause: lastError
    });
  }
}

export default {
  fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    if (url.pathname === "/_cloudflare/health") {
      return Promise.resolve(Response.json({
        service: "aniworld-studio-gateway",
        platform: "cloudflare",
        status: "ok"
      }));
    }
    return env.ANIWORLD_API.getByName("aniworld-api").fetch(request);
  }
} satisfies ExportedHandler<Env>;
