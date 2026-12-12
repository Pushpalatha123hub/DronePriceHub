
// ==========================================
// DronePriceHub - Common JavaScript
// ==========================================

// Select HTML elements
const $ = s => document.querySelector(s);

// Format prices in Indian Rupees
const inr = n =>
    n == null
        ? "–"
        : "₹" + Number(n).toLocaleString("en-IN");

// Escape HTML to prevent HTML injection
const esc = s =>
    String(s ?? "").replace(/[&<>"']/g, c => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    }[c]));

// Allow only HTTP and HTTPS URLs
const safeUrl = u =>
    /^https?:\/\//i.test(u || "") ? u : "#";


// ==========================================
// API REQUEST FUNCTION
// ==========================================

async function api(path, opts = {}) {

    const headers = {
        "Content-Type": "application/json",
        ...(opts.headers || {})
    };

    const options = {
        credentials: "same-origin",
        ...opts,
        headers,
        body: opts.body
            ? JSON.stringify(opts.body)
            : undefined
    };

    const response = await fetch(path, options);

    let data = {};

    try {
        data = await response.json();
    } catch (error) {
        data = {};
    }

    if (!response.ok) {

        throw new Error(
            typeof data.detail === "string"
                ? data.detail
                : "Please check the details you entered."
        );

    }

    return data;
}


// ==========================================
// LOAD HEADER
// ==========================================

// opts.search = true displays a search bar inside the header.
// Used by the main page.

async function loadHeader(opts = {}) {

    let user = null;

    // Get logged-in user information
    try {

        const response = await api("/api/me");

        user = response.user || null;

    } catch (error) {

        user = null;

    }

    // Optional search bar
    const search = opts.search
        ? `
            <form class="hsearch" id="f" role="search">

                <input
                    id="q"
                    placeholder="Search drone parts, e.g. tattu 4s battery"
                    aria-label="Search drone parts"
                    autocomplete="off"
                >

                <button class="hgo" id="btn" type="submit">
                    Search
                </button>

            </form>
        `
        : "";

    // Header HTML
    $("#top").innerHTML = `
        <div class="top-in">

            <a class="logo" href="/">
                DRONEPRICEHUB
            </a>

            ${search}

            <nav class="nav">

                ${
                    user && user.is_admin
                        ? '<a href="/admin">Stores</a>'
                        : ""
                }

                ${
                    user
                        ? `
                            <span class="hi">
                                Hi, ${esc(user.name)}
                            </span>

                            <a href="#" id="signout">
                                Sign out
                            </a>
                        `
                        : `
                            <a href="/login">Sign in</a>

                            <a class="cta" href="/signup">
                                Sign up
                            </a>
                        `
                }

            </nav>

        </div>
    `;


    // ======================================
    // SIGN OUT
    // ======================================

    const signout = $("#signout");

    if (signout) {

        signout.onclick = async event => {

            event.preventDefault();

            try {

                await api("/api/logout", {
                    method: "POST"
                });

                location.href = "/";

            } catch (error) {

                alert("Unable to sign out: " + error.message);

            }

        };

    }

    return user;

}
