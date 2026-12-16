/**
 * EifelOS — the Real Phone card in Settings on the PC: the switch, the QR code and short code to
 * pair a phone, and the list of paired phones.
 */

import { tip } from "./tips.js";

const SVG = "http://www.w3.org/2000/svg";

function make(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text != null) el.textContent = text;
  return el;
}

function row(tipKey, label, value, onClick, cls = "") {
  const btn = tip(make("button", `set-row nav-item ${cls}`), tipKey);
  btn.type = "button";
  btn.append(make("span", "", label), make("strong", "", value));
  btn.addEventListener("click", onClick);
  return btn;
}

function drawQr(rows) {
  const size = rows.length + 8; // a code needs four empty squares on every side
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", `0 0 ${size} ${size}`);
  svg.setAttribute("class", "rp-qr");
  svg.setAttribute("shape-rendering", "crispEdges");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "QR code to pair a phone");
  const path = document.createElementNS(SVG, "path");
  let d = "";
  rows.forEach((line, y) => {
    for (const run of line.matchAll(/1+/g)) d += `M${run.index + 4} ${y + 4}h${run[0].length}v1h-${run[0].length}z`;
  });
  path.setAttribute("d", d);
  svg.append(path);
  return svg;
}

export function createPhoneList({ host, apiReq, showNotif }) {
  let data = null;
  let pairing = null; // { code, link, qr, until }
  let armed = null;
  let timer = 0;

  async function send(method, path, body) {
    try {
      data = await apiReq(method, path, body);
      if (data.code) pairing = { ...data, until: Date.now() + data.code_left_sec * 1000 };
      else if (!data.code_left_sec) pairing = null;
    } catch (err) {
      showNotif("Real Phone", err.message, "!", 4200, "warn");
    }
    render();
  }

  function pairCard() {
    const left = Math.max(0, Math.round((pairing.until - Date.now()) / 1000));
    const card = tip(make("div", "set-slider-card rp-pair"), "phones.code");
    card.append(drawQr(pairing.qr));
    card.append(make("strong", "rp-code", `${pairing.code.slice(0, 3)} ${pairing.code.slice(3)}`));
    card.append(make("p", "rp-note", `Scan this with your phone's camera. Or open ${pairing.link} on the phone and type the code.`));
    card.append(make("p", "rp-note", `Works once, for ${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")} more.`));
    return card;
  }

  function phoneRow(phone) {
    const isArmed = armed === phone.id;
    const seen = phone.online ? "connected" : `last seen ${new Date(phone.seen_at * 1000).toLocaleDateString()}`;
    return row("phones.remove", `${phone.name} · ${seen}`, isArmed ? "Confirm?" : "Remove", () => {
      if (isArmed) {
        armed = null;
        send("POST", "/api/phones/remove", { id: phone.id });
        return;
      }
      armed = phone.id;
      setTimeout(() => {
        armed = null;
        render();
      }, 3500);
      render();
    });
  }

  function render() {
    clearTimeout(timer);
    if (!data || !host) return;
    if (pairing && pairing.until <= Date.now()) pairing = null;
    const parts = [
      row("phones.switch", "Real Phone", data.enabled ? "ON" : "OFF", () => send("POST", "/api/phones/config", { enabled: !data.enabled })),
    ];
    if (data.enabled) {
      if (data.address) {
        parts.push(tip(make("p", "rp-note", `Phones reach this PC at ${data.address}`), "phones.address"));
        parts.push(row("phones.pair", "Pair a Phone", pairing ? "New Code" : "Show Code ›", () => send("POST", "/api/phones/code", {}), "accent"));
        if (pairing) parts.push(pairCard());
      } else {
        parts.push(make("p", "rp-note warn", data.error || "This PC is not on a home network right now."));
      }
      parts.push(...data.phones.map(phoneRow));
    } else {
      parts.push(make("p", "rp-note", "Use EifelRP on your own phone over your home Wi-Fi. While this is off, only this PC can reach it."));
    }
    host.replaceChildren(...parts);
    if (pairing) timer = setTimeout(render, 1000);
  }

  return { refresh: () => send("GET", "/api/phones") };
}
