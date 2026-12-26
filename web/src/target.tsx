// Which target the page shows, and the choice of another one.

import { useId, useState, type FormEvent } from "react";
import { post, type Kept, type Target } from "./api.ts";
import { useLoaded } from "./dashboard.ts";
import { uptime } from "./format.ts";

const ADDRESS = /^([^\s:]+)(?::(\d+))?$/;

export function TargetLine({ target }: { target: Target }) {
  const [isOpen, setOpen] = useState(false);
  const { address, firmware, uptime_ms } = target;
  const isNeeded = address === null;
  return (
    <section className="target" aria-label="Target">
      {isNeeded ? (
        <p>No target yet. Enter its address to connect. The history and saved results also work without one.</p>
      ) : (
        <p>
          {firmware ? `Firmware ${firmware.fw} on ${firmware.board}, Zephyr ${firmware.zephyr}` : "No firmware yet"} at{" "}
          {address}
          {uptime_ms !== null && `, running for ${uptime(uptime_ms)}`}{" "}
          <button type="button" aria-expanded={isOpen} onClick={() => setOpen(!isOpen)}>
            Change target
          </button>
        </p>
      )}
      {(isOpen || isNeeded) && <TargetForm chosen={() => setOpen(false)} />}
    </section>
  );
}

function TargetForm({ chosen }: { chosen: () => void }) {
  const [refused, setRefused] = useState<string | null>(null);
  const { answer } = useLoaded<Kept>("history"); // without a history, there is nothing to suggest
  const known = [...new Set(answer.data?.runs.map((run) => run.address))];
  const list = useId();

  const choose = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const text = String(new FormData(event.currentTarget).get("address")).trim();
    const [, host, port] = ADDRESS.exec(text) ?? [];
    if (!host) {
      setRefused("write a name or an IPv4 address, such as 192.0.2.1 or 192.0.2.1:4243.");
      return;
    }
    const { missing } = await post<Target>("target", port ? { host, port: Number(port) } : { host });
    setRefused(missing);
    if (missing === null) chosen();
  };

  return (
    <form onSubmit={choose}>
      <label>
        Address of the target <input type="text" name="address" list={list} placeholder="192.0.2.1" required />
      </label>
      <datalist id={list}>
        {known.map((address) => (
          <option key={address} value={address} />
        ))}
      </datalist>
      <button type="submit">Connect</button>
      <span className="note">Without a port, it is 4243.</span>
      {refused && <p role="alert">Not changed: {refused}</p>}
    </form>
  );
}
