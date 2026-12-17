(() => {
const siteRoot = new URL("./", document.currentScript.src);
const pages = [
  ["./", "Home"],
  ["journals/", "Journals"],
  ["for-authors.html", "For Authors"],
  ["publishing-policies.html", "Research Policies"],
  ["awards.html", "Awards"],
  ["research-services.html", "Research Services"],
  ["research-visibility.html", "Research Visibility"]
];

function currentPage() {
  const path = location.pathname.slice(siteRoot.pathname.length);
  if (path.startsWith("journals/") || path === "journals.html" || path === "journal-search.html") return "journals/";
  if (!path || path === "index.html") return "./";
  const servicePages = ["journal-publishing-support.html", "digital-library-support.html", "conference-support.html", "society-partnerships.html"];
  return servicePages.includes(path) ? "research-services.html" : path;
}

function renderHeader() {
  const target = document.querySelector("[data-site-header]");
  if (!target) return;

  const stylesheet = document.createElement("link");
  stylesheet.rel = "stylesheet";
  stylesheet.href = new URL("site-navigation.css", siteRoot).href;
  document.head.append(stylesheet);

  const active = currentPage();
  target.className = "academy-header";
  target.innerHTML = `<div class="academy-header-inner">
    <a href="${siteRoot.href}" class="academy-brand" aria-label="i-Proclaim Research Academy home">
      <img src="${new URL("i-proclaim-logo.png", siteRoot).href}" alt="i-Proclaim.com">
    </a>
    <button class="academy-menu-button" type="button" aria-label="Toggle navigation" aria-expanded="false" aria-controls="academy-navigation">☰</button>
    <nav id="academy-navigation" class="academy-navigation" aria-label="Main navigation">${pages.map(([href, label]) => `<a href="${new URL(href, siteRoot).href}"${active === href ? ' aria-current="page"' : ""}>${label}</a>`).join("")}</nav>
  </div>`;
  const button = target.querySelector(".academy-menu-button");
  const nav = target.querySelector(".academy-navigation");
  button.addEventListener("click", () => {
    const open = nav.classList.toggle("open");
    button.textContent = open ? "×" : "☰";
    button.setAttribute("aria-expanded", String(open));
  });
}

function renderFooter() {
  const target = document.querySelector("[data-site-footer]");
  if (!target) return;
  target.className = "footer";
  target.innerHTML = `<div class="footer-grid">
    <div class="footer-about"><a href="./" class="footer-brand"><img src="i-proclaim-logo.png" alt="i-Proclaim.com"></a><p>An independent platform supporting scholarly publication, research development, academic collaboration and responsible knowledge dissemination.</p><address class="contact-block" id="contact"><strong>Contact</strong><a href="tel:+601156517351">+60 11-5651 7351</a><span>Kuala Lumpur, Malaysia</span><span>21-09-06, Taman Bukit Angkasa,<br>Off Pantai Dalam, 59200 Kuala Lumpur, Malaysia</span><strong>Support Email</strong><a href="mailto:support@i-proclaim.com">support@i-proclaim.com</a></address></div>
    <div><h2>Journals</h2><a href="journals.html">Our Journals</a><a href="for-authors.html">For Authors</a><a href="publishing-policies.html">Publishing Policies</a></div>
    <div><h2>Awards</h2><a href="publication-citation.html">Publication Citation</a><a href="publication-excellence.html">Publication Excellence</a><a href="book-awards.html">Book Awards</a><a href="eligibility-criteria.html">Eligibility Criteria</a><a href="winner-benefits.html">What Do Winners Receive?</a><a href="apply-award.html">Apply for an Award</a><a href="events-research-meet.html">Events &amp; Research Meet</a></div>
    <div><h2>Research Services</h2><a href="journal-publishing-support.html">Journal Publishing Support</a><a href="digital-library-support.html">Digital Library Support</a><a href="conference-support.html">Conference Support</a><a href="society-partnerships.html">Society Partnerships</a></div>
    <div><h2>Visibility</h2><a href="research-visibility.html">Profile Support</a><a href="https://medium.com/@abcprojects" target="_blank" rel="noreferrer">Research Insights</a><a href="https://abcprojects.org/immigration-support/" target="_blank" rel="noreferrer">Immigration Profile</a><a href="https://abcprojects.org/resources/research-profile-checklist/" target="_blank" rel="noreferrer">Research Profile Checklist</a><a href="https://abcprojects.org/contact/" target="_blank" rel="noreferrer">Free Profile Review</a></div>
  </div><div class="footer-bottom"><span>© ${new Date().getFullYear()} i-Proclaim Research Academy</span><span><a href="privacy.html">Privacy</a><a href="legal.html">Legal</a><a href="cookies.html">Cookies</a></span></div>`;
}

const videos = [
  ["ftyqNV5WpYQ", "Research and scholarly publishing"], ["apyH-9ZdiCI", "Academic collaboration"],
  ["AjI7rGRwPlE", "Research communication"], ["JohiaSMh_nU", "Publication support"],
  ["KD3fru6ctw0", "Knowledge dissemination"], ["kCorzxOWX2U", "Supporting researchers"],
  ["awk8MSSMBVE", "Research development"], ["dHNYOn85YZw", "Academic contribution"],
  ["t7i_hxEyXMg", "Publishing perspectives"], ["3zZa6oxRvYg", "The i-Proclaim community"]
];

function renderCarousels() {
  document.querySelectorAll("[data-video-carousel]").forEach(section => {
    let start = 0;
    let autoAdvance;
    let isPlaying = false;
    const grid = section.querySelector(".video-grid");
    const draw = () => {
      if (isPlaying) return;
      grid.innerHTML = Array.from({length: 4}, (_, i) => videos[(start + i) % videos.length]).map(([id, caption]) => `<article class="video-card"><button class="video-thumb" type="button" data-video="${id}" data-caption="${caption}" style="background-image:url('https://i.ytimg.com/vi/${id}/hqdefault.jpg')" aria-label="Play ${caption}"><span>▶</span></button><h3>${caption}</h3></article>`).join("");
      grid.querySelectorAll("[data-video]").forEach(button => button.addEventListener("click", () => {
        isPlaying = true;
        clearInterval(autoAdvance);
        const iframe = document.createElement("iframe");
        iframe.src = `https://www.youtube-nocookie.com/embed/${button.dataset.video}?autoplay=1&rel=0&playsinline=1`;
        iframe.title = button.dataset.caption;
        iframe.allow = "autoplay; encrypted-media; picture-in-picture";
        iframe.allowFullscreen = true;
        button.replaceWith(iframe);
      }));
    };
    section.querySelector("[data-prev]").addEventListener("click", () => { isPlaying = false; start = (start - 1 + videos.length) % videos.length; draw(); });
    section.querySelector("[data-next]").addEventListener("click", () => { isPlaying = false; start = (start + 1) % videos.length; draw(); });
    draw();
    autoAdvance = setInterval(() => { start = (start + 1) % videos.length; draw(); }, 5000);
  });
}

function renderJournalPolicyReturnLinks() {
  const path = location.pathname.slice(siteRoot.pathname.length);
  const sections = {
    "for-authors.html": ["requirements", "charges"],
    "publishing-policies.html": ["peer-review", "ethics", "corrections", "copyright-licensing"]
  }[path];
  if (!Array.isArray(sections)) return;

  const journal = new URLSearchParams(location.search).get("journal");
  if (!["gdeb", "apjee", "ajhal", "abcjar"].includes(journal)) return;

  const destination = new URL(`journals/${journal}/#journal-policies`, siteRoot).href;
  for (const id of sections) {
    const heading = document.getElementById(id)?.querySelector("h2");
    if (!heading) continue;
    const link = document.createElement("a");
    link.className = "journal-policy-return";
    link.href = destination;
    link.textContent = `← Back to ${journal.toUpperCase()} policies`;
    heading.after(link);
  }
}

function initializeSite() {
  renderHeader();
  renderJournalPolicyReturnLinks();
  renderFooter();
  renderCarousels();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initializeSite, { once: true });
} else {
  initializeSite();
}
})();
