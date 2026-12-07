import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { LobbySnapshot } from "../types";

const api = vi.hoisted(() => ({ getLobby: vi.fn() }));
vi.mock("../api", () => api);

import { useLobbySocket } from "./useLobbySocket";

class TestWebSocket {
  static instances: TestWebSocket[] = [];
  private listeners = new Map<string, Array<(event: Event) => void>>();

  constructor(readonly url: string) {
    TestWebSocket.instances.push(this);
  }

  addEventListener(type: string, listener: EventListenerOrEventListenerObject) {
    const callback =
      typeof listener === "function"
        ? listener
        : (event: Event) => listener.handleEvent(event);
    const listeners = this.listeners.get(type) ?? [];
    listeners.push(callback);
    this.listeners.set(type, listeners);
  }

  close() {
    this.emit("close");
  }

  emit(type: string, event: Event = new Event(type)) {
    this.listeners.get(type)?.forEach((listener) => listener(event));
  }
}

describe("useLobbySocket", () => {
  beforeEach(() => {
    TestWebSocket.instances = [];
    api.getLobby.mockResolvedValue({} as LobbySnapshot);
    vi.useFakeTimers();
    vi.stubGlobal("WebSocket", TestWebSocket);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("reconnects after disconnect and reloads the current snapshot", async () => {
    const onSnapshot = vi.fn();
    const onError = vi.fn();
    const { unmount } = renderHook(() =>
      useLobbySocket({ lobbyId: 25, userId: 7, onSnapshot, onError }),
    );

    act(() => TestWebSocket.instances[0].emit("close"));
    act(() => vi.advanceTimersByTime(1000));

    expect(TestWebSocket.instances).toHaveLength(2);
    expect(TestWebSocket.instances[1].url).toContain("/ws/lobby/25/");

    await act(async () => {
      TestWebSocket.instances[1].emit("open");
      await Promise.resolve();
    });

    expect(api.getLobby).toHaveBeenCalledWith(25);
    expect(onSnapshot).toHaveBeenCalled();
    unmount();
  });
});
