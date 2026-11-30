import { useEffect, useRef, useState } from "react";
import type { Catalog } from "../types";
import type { ConnectionState, Health, LocalSession, RemoteGateway } from "../lib/remoteGateway";
import type { MembershipStatus } from "../lib/account";
import { bindAccountSnapshotRefresh, createAccountSnapshotSync } from "../lib/accountSnapshotSync";
import type { AccountSnapshotSync } from "../lib/accountSnapshotSync";

const HEALTH_POLL_MS = 15000;

/**
 * Everything the shell knows about the local service: session, catalog, health,
 * membership account and the event-stream connection. Read-only; nothing here
 * sends a measurement.
 */
export function useRuntimeStatus(gateway: RemoteGateway, onError: (message: string) => void) {
  const [session, setSession] = useState<LocalSession>();
  const [catalog, setCatalog] = useState<Catalog>();
  const [health, setHealth] = useState<Health>();
  const [account, setAccount] = useState<MembershipStatus>();
  const [accountUnavailable, setAccountUnavailable] = useState(false);
  const accountSync = useRef<AccountSnapshotSync | undefined>(undefined);
  const [connection, setConnection] = useState<ConnectionState>("connecting");

  const refreshHealth = () =>
    void gateway
      .health()
      .then(setHealth)
      .catch(() => {});

  const refresh = () => {
    void gateway
      .session()
      .then(setSession)
      .catch(cause => onError(String(cause.message)));
    void gateway
      .catalog()
      .then(setCatalog)
      .catch(cause => onError(String(cause.message)));
    void gateway
      .health()
      .then(setHealth)
      .catch(cause => onError(String(cause.message)));
    void accountSync.current?.refresh(true);
  };

  useEffect(() => {
    // Construct per effect setup so StrictMode's cleanup/setup cannot reuse a
    // disposed synchronizer. Pending GETs from the old instance are ignored.
    const sync = createAccountSnapshotSync({
      readStatus: () => gateway.accountStatus(),
      onStatus: next => {
        setAccount(next);
        setAccountUnavailable(false);
      },
      onUnavailable: () => setAccountUnavailable(true),
    });
    accountSync.current = sync;
    const unbind = bindAccountSnapshotRefresh(sync, {
      windowTarget: window,
      documentTarget: document,
      visible: () => document.visibilityState === "visible",
      subscribeConnection: listener => gateway.connection(listener),
      onConnection: setConnection,
    });
    refresh();
    const timer = setInterval(() => {
      refreshHealth();
      void sync.refresh();
    }, HEALTH_POLL_MS);
    return () => {
      clearInterval(timer);
      unbind();
      sync.dispose();
      if (accountSync.current === sync) accountSync.current = undefined;
    };
  }, [gateway]);

  /** The account dialog already holds a fresh snapshot; adopt it and re-read health. */
  const acceptAccount = (next: MembershipStatus) => {
    accountSync.current?.accept(next);
    refreshHealth();
  };

  return { session, catalog, health, account, accountUnavailable, connection, refresh, acceptAccount };
}
