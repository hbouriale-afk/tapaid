// Talks to TapAid Core (the FastAPI server on Render). The mobile app sends its login token as a Bearer header.
import { Incident, Label } from "./logic";

export class Api {
  constructor(public server: string, private token: string | null = null) {}

  private async call<T>(path: string, body?: unknown): Promise<T> {
    const res = await fetch(this.server + path, {
      method: body === undefined ? "GET" : "POST",
      headers: {
        "Content-Type": "application/json",
        ...(this.token ? { Authorization: `Bearer ${this.token}` } : {}),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (res.status === 401) throw new Error("unauthorized");
    if (!res.ok) throw new Error(`Server answered ${res.status}`);
    return res.json() as Promise<T>;
  }

  async login(username: string, password: string): Promise<string> {
    const r = await this.call<{ token: string }>("/login", { username, password });
    this.token = r.token;
    return r.token;
  }

  incidents() {
    return this.call<{ pending: Incident[]; done: Incident[] }>("/api/incidents");
  }

  approve(id: number) {
    return this.call(`/api/incidents/${id}/verdict`, { verdict: "approved" });
  }

  changeLabel(id: number, label: Label) {
    return this.call(`/api/incidents/${id}/verdict`, { verdict: "overridden", label });
  }

  simulate(scenario: string) {
    return this.call("/api/simulate", { scenario });
  }
}
