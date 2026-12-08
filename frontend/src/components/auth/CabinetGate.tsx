import { type FormEvent, type ReactNode, createContext, useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, ApiError, setApiCabinet } from "@/api/client";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { useTranslation } from "@/lib/i18n";

/** Identity returned by the authenticated session endpoint. */
interface Identity {
  id: string;
  login: string;
  owner: boolean;
}

export const CabinetId = createContext("");
const SESSION_CHANGE = "aurum:session-change";

/** Client access state shown to the installation owner. */
interface Client {
  id: string;
  login: string;
  active: boolean;
}

type CabinetPanel = "clients" | "password";

export interface CabinetControls {
  login: string;
  owner: boolean;
  panel: CabinetPanel | null;
  togglePanel: (panel: CabinetPanel) => void;
  closePanel: () => void;
  logout: () => void;
}

/** Check the current session and mount the financial app for the signed-in cabinet. */
export function CabinetGate({ children }: { children: (controls: CabinetControls, panelContent: ReactNode, error: string | null) => ReactNode }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [identity, setIdentity] = useState<Identity | null | undefined>();
  const [panel, setPanel] = useState<CabinetPanel | null>(null);
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    /** Clear cabinet state and return to the sign-in form. */
    function clear() {
      setApiCabinet(null);
      queryClient.clear();
      localStorage.removeItem("aurum:chat-view");
      localStorage.removeItem("aurum:chat-thread");
      setPanel(null);
      setIdentity(null);
    }
    /** Reload after another tab changes the shared session cookie. */
    function onSessionChange(event: StorageEvent) {
      if (event.key === SESSION_CHANGE) window.location.reload();
    }
    window.addEventListener("storage", onSessionChange);
    window.addEventListener("aurum:unauthorized", clear);
    void api.get<Identity>("/auth/me").then(
      (user) => {
        if (live) {
          setApiCabinet(user.id);
          setIdentity(user);
        }
      },
      (failure: unknown) => {
        if (!live) return;
        clear();
        setError(!(failure instanceof ApiError && failure.status === 401));
      },
    );
    return () => {
      live = false;
      window.removeEventListener("aurum:unauthorized", clear);
      window.removeEventListener("storage", onSessionChange);
    };
  }, [queryClient]);

  /** Submit the credentials and notify other tabs after sign-in. */
  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    setError(false);
    setBusy(true);
    try {
      const user = await api.post<Identity>("/auth/login", data);
      queryClient.clear();
      setApiCabinet(user.id);
      setIdentity(user);
      localStorage.setItem(SESSION_CHANGE, String(Date.now()));
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  /** Revoke the current session and notify other tabs after sign-out. */
  async function logout() {
    setError(false);
    try {
      await api.post("/auth/logout", {});
      window.dispatchEvent(new Event("aurum:unauthorized"));
      localStorage.setItem(SESSION_CHANGE, String(Date.now()));
    } catch {
      setError(true);
    }
  }

  if (identity === undefined) return null;
  if (!identity) {
    return (
      <main className="mx-auto max-w-sm px-4 py-12">
        <h1 className="mb-6 text-2xl font-semibold">Aurum</h1>
        <form className="grid gap-3" onSubmit={(event) => void login(event)}>
          <label>{t("cabinet.login")}<Input name="login" autoComplete="username" required maxLength={64} /></label>
          <label>{t("cabinet.password")}<Input name="password" type="password" autoComplete="current-password" required /></label>
          <Button type="submit" disabled={busy}>{t("cabinet.signIn")}</Button>
          {error && <p role="alert">{t("cabinet.loginFailed")}</p>}
        </form>
      </main>
    );
  }
  const controls: CabinetControls = {
    login: identity.login,
    owner: identity.owner,
    panel,
    togglePanel: (next) => setPanel((current) => current === next ? null : next),
    closePanel: () => setPanel(null),
    logout: () => void logout(),
  };
  const panelContent = panel === "clients" && identity.owner
    ? <Clients />
    : panel === "password" && <PasswordForm onSuccess={controls.closePanel} />;

  return (
    <CabinetId.Provider value={identity.id}>
      {children(controls, panelContent, error ? t("cabinet.failed") : null)}
    </CabinetId.Provider>
  );
}

/** Let the signed-in user replace their password. */
function PasswordForm({ onSuccess }: { onSuccess: () => void }) {
  const { t } = useTranslation();
  const [failed, setFailed] = useState(false);
  const [showCurrent, setShowCurrent] = useState(false);
  const [showNew, setShowNew] = useState(false);
  const [passwordLength, setPasswordLength] = useState(0);
  const minLength = 12;
  const maxLength = 256;
  /** Submit the current and replacement passwords. */
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const formData = new FormData(form);
    const length = Array.from(String(formData.get("password") ?? "")).length;
    setPasswordLength(length);
    setFailed(false);
    if (length < minLength || length > maxLength) {
      const field = form.elements.namedItem("password") as HTMLInputElement;
      field.setCustomValidity(t("cabinet.passwordLength", { min: minLength, max: maxLength }));
      field.reportValidity();
      return;
    }
    try {
      await api.post("/auth/password", Object.fromEntries(formData));
      if (form.isConnected) onSuccess();
    } catch {
      setFailed(true);
    }
  }
  return (
    <form className="mx-auto grid max-w-sm gap-3 px-4 py-6" onSubmit={(event) => void submit(event)}>
      <div>
        <label htmlFor="current-password">{t("cabinet.currentPassword")}</label>
        <div className="flex items-center gap-2">
          <Input id="current-password" className="min-w-0" type={showCurrent ? "text" : "password"} name="current_password" autoComplete="current-password" required />
          <Button type="button" variant="secondary" aria-label={t(showCurrent ? "cabinet.hidePasswordFor" : "cabinet.showPasswordFor", { field: t("cabinet.currentPassword") })} aria-controls="current-password" onClick={() => setShowCurrent(!showCurrent)}>
            {t(showCurrent ? "cabinet.hidePassword" : "cabinet.showPassword")}
          </Button>
        </div>
      </div>
      <div>
        <label htmlFor="new-password">{t("cabinet.newPassword")}</label>
        <div className="flex items-center gap-2">
          <Input id="new-password" className="min-w-0" type={showNew ? "text" : "password"} name="password" autoComplete="new-password" aria-describedby="new-password-help" required onChange={(event) => {
            event.currentTarget.setCustomValidity("");
            setPasswordLength(Array.from(event.currentTarget.value).length);
          }} />
          <Button type="button" variant="secondary" aria-label={t(showNew ? "cabinet.hidePasswordFor" : "cabinet.showPasswordFor", { field: t("cabinet.newPassword") })} aria-controls="new-password" onClick={() => setShowNew(!showNew)}>
            {t(showNew ? "cabinet.hidePassword" : "cabinet.showPassword")}
          </Button>
        </div>
        <div id="new-password-help" className="mt-1 text-sm">
          <p>{t("cabinet.passwordLength", { min: minLength, max: maxLength })}</p>
          <p>{t("cabinet.passwordCount", { count: passwordLength })}</p>
          {passwordLength < minLength && <p>{t("cabinet.passwordRemaining", { count: minLength - passwordLength })}</p>}
          {passwordLength > maxLength && <p>{t("cabinet.passwordExcess", { count: passwordLength - maxLength })}</p>}
        </div>
      </div>
      <Button type="submit">{t("cabinet.change")}</Button>
      {failed && <p role="alert">{t("cabinet.failed")}</p>}
    </form>
  );
}

/** Show the owner controls for creating clients and managing access. */
function Clients() {
  const { t } = useTranslation();
  const [clients, setClients] = useState<Client[]>([]);
  const [password, setPassword] = useState("");
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void api.get<Client[]>("/clients").then(setClients, () => setFailed(true));
  }, []);

  /** Run a client-management action and refresh the client list. */
  async function change(action: () => Promise<unknown>) {
    setBusy(true);
    setFailed(false);
    setPassword("");
    try {
      await action();
      setClients(await api.get<Client[]>("/clients"));
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  /** Create a client and display the issued password. */
  function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    void change(async () => {
      const result = await api.post<{ password: string }>("/clients", data);
      setPassword(result.password);
      form.reset();
    });
  }

  return (
    <section className="mx-auto grid max-w-2xl gap-4 px-4 py-6">
      <form className="flex flex-wrap items-end gap-2" onSubmit={create}>
        <label>{t("cabinet.login")}<Input name="login" required maxLength={64} /></label>
        <Button type="submit" disabled={busy}>{t("cabinet.create")}</Button>
      </form>
      {failed && <p role="alert">{t("cabinet.failed")}</p>}
      {password && <p role="status">{t("cabinet.issued")} <code className="break-all">{password}</code></p>}
      <ul className="grid gap-2">
        {clients.map((client) => (
          <li key={client.id} className="flex flex-wrap items-center gap-2">
            <span className="mr-auto break-all">{client.login}</span>
            <Button disabled={busy} onClick={() => void change(() => api.patch(`/clients/${client.id}`, { active: !client.active }))}>
              {t(client.active ? "cabinet.block" : "cabinet.enable")}
            </Button>
            <Button disabled={busy} onClick={() => void change(async () => {
              const result = await api.post<{ password: string }>(`/clients/${client.id}/password`, {});
              setPassword(result.password);
            })}>{t("cabinet.reset")}</Button>
          </li>
        ))}
      </ul>
    </section>
  );
}
