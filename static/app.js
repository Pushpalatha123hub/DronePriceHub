const $ = s => document.querySelector(s);
const inr = n => n == null ? "–" : "₹" + Number(n).toLocaleString("en-IN");
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
<<<<<<< HEAD
const safeUrl = u => /^https?:\/\//i.test(u || "") ? u : "#";
=======
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552

async function api(path, opts = {}) {
  const r = await fetch(path, {credentials: "same-origin", ...opts,
    headers: {"Content-Type": "application/json"},
    body: opts.body ? JSON.stringify(opts.body) : undefined});
  let d = {}; try { d = await r.json(); } catch (e) {}
  if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Please check the details you entered.");
  return d;
}

<<<<<<< HEAD
// opts.search = true puts the search bar inside the header (used by the main page)
async function loadHeader(opts = {}) {
  let user = null;
  try { user = (await api("/api/me")).user; } catch (e) {}
  const search = opts.search ? `<form class="hsearch" id="f" role="search">
      <input id="q" placeholder="Search drone parts, e.g. tattu 4s battery" aria-label="Search drone parts" autocomplete="off">
      <button class="hgo" id="btn">Search</button></form>` : "";
  $("#top").innerHTML = `<div class="top-in"><a class="logo" href="/">DRONEPRICEHUB</a>${search}<nav class="nav">
    ${user && user.is_admin ? '<a href="/admin">Stores</a>' : ""}
    ${user ? `<span class="hi">Hi, ${esc(user.name)}</span><a href="#" id="signout">Sign out</a>`
           : '<a href="/login">Sign in</a><a class="cta" href="/signup">Sign up</a>'}</nav></div>`;
  const o = $("#signout");
  if (o) o.onclick = async e => { e.preventDefault(); await api("/api/logout", {method: "POST"}); location.href = "/"; };
  return user;
}
=======
async function loadHeader() {
  let user = null;
  try { user = (await api("/api/me")).user; } catch (e) {}
  $("#top").innerHTML = `<div class="top-in"><a class="logo" href="/">Drone<b>Price</b>Hub</a><nav class="nav">
    ${user && user.is_admin ? '<a href="/admin">Stores</a>' : ""}
    ${user ? `<span class="meta">Hi, ${esc(user.name)}</span><a href="#" id="out">Sign out</a>`
           : '<a href="/login">Sign in</a><a class="cta" href="/signup">Sign up</a>'}</nav></div>`;
  const o = $("#out");
  if (o) o.onclick = async e => { e.preventDefault(); await api("/api/logout", {method: "POST"}); location.href = "/"; };
  return user;
}
>>>>>>> 419fb2c2f7e2b3acbb00efb60f1a6afa5282c552
