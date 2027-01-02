{
  const siteRoot = new URL("../../", document.currentScript.src);
  const footer = document.createElement("footer");
  footer.className = "journal-footer";
  const inner = document.createElement("div");
  inner.className = "wrap journal-footer-inner";
  const copyright = document.createElement("span");
  const publisher = document.createElement("a");
  publisher.href = siteRoot.href;
  publisher.textContent = "i-Proclaim Research Academy";
  copyright.append(`© ${new Date().getFullYear()} `, publisher);

  const policies = document.createElement("nav");
  policies.setAttribute("aria-label", "Publisher policies");
  for (const label of ["Privacy", "Legal", "Cookies"]) {
    const link = document.createElement("a");
    link.href = new URL(label.toLowerCase() + ".html", siteRoot).href;
    link.textContent = label;
    policies.append(link);
  }
  inner.append(copyright, policies);
  footer.append(inner);
  const existing = document.querySelector("body > footer");
  if (existing) existing.replaceWith(footer);
  else document.body.append(footer);
}

{
  const navigation = document.querySelector(".site-header .nav-links");
  if (navigation && document.currentScript?.src) {
    const journals = new URL("../", document.currentScript.src);
    const destinations = [
      ["All Journals", journals],
    ];
    for (const [label, destination] of destinations) {
      const link = document.createElement("a");
      link.href = destination.href;
      link.textContent = label;
      link.dataset.journalPortal = "";
      navigation.append(link);
    }
  }
}

const citationJournal = document.querySelector('meta[name="citation_journal_title"]')?.content.trim();
const citationVolume = document.querySelector('meta[name="citation_volume"]')?.content.trim();

if (citationJournal && citationVolume) {
  const escapePattern = (value) => value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const publication = new RegExp(
    "(^|[.\\s])" + escapePattern(citationJournal) + "\\s*,\\s*" +
    escapePattern(citationVolume) + "(?:\\s*(?=[(,.;])|\\s*$)", "i"
  );
  for (const citation of document.querySelectorAll(".citation p")) {
    if (citation.querySelector("em, i")) continue;
    for (const node of citation.childNodes) {
      if (node.nodeType !== Node.TEXT_NODE) continue;
      const match = publication.exec(node.data);
      if (!match) continue;
      const start = match.index + match[1].length;
      const end = match.index + match[0].length;
      const italic = document.createElement("em");
      italic.textContent = citationJournal + ", " + citationVolume;
      const suffix = node.data.slice(end);
      node.replaceWith(node.data.slice(0, start), italic, suffix ? suffix : "");
      break;
    }
  }
}

document.querySelectorAll(".copy-citation").forEach((button) => {
  if (!navigator.clipboard?.writeText) return;
  const section = button.closest(".citation");
  const citation = section.querySelector("p");
  const status = section.querySelector(".copy-status");
  button.hidden = false;

  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(citation.textContent.trim());
      status.textContent = "Citation copied.";
    } catch {
      status.textContent = "Select and copy the citation above.";
    }
  });
});

async function showSimilarArticles(section) {
  const indexUrl = new URL(section.dataset.similarIndex, location.href);
  const response = await fetch(indexUrl);
  if (!response.ok) return;
  const articles = await response.json();
  const doi = document.querySelector('meta[name="citation_doi"]')?.content;
  const words = (value) => new Set(value.toLowerCase().match(/[a-z]{4,}/g) ?? []);
  const current = articles.find((article) => article.doi === doi);
  if (!current) return;
  const terms = words(current.keywords ?? "");
  const matches = articles.flatMap((article) => {
    if (!article.doi || article.doi === doi || !article.url?.startsWith("journals/")) return [];
    const url = new URL(article.url, indexUrl);
    if (url.origin !== indexUrl.origin || !url.pathname.startsWith(new URL("journals/", indexUrl).pathname)) return [];
    const common = [...words(article.keywords ?? "")].filter((term) => terms.has(term)).length;
    return common >= 2 ? [{ article, url, common }] : [];
  }).sort((a, b) => b.common - a.common).slice(0, 5);

  const list = section.querySelector("[data-similar-results]");
  if (!matches.length) {
    section.querySelector("[data-similar-empty]").textContent = "No closely related articles found in the current collection.";
    return;
  }
  for (const { article, url } of matches) {
    const item = document.createElement("li");
    const link = document.createElement("a");
    link.href = url.href;
    link.textContent = article.title;
    item.append(link, ` · ${article.journal} · ${article.year}`);
    list.append(item);
  }
  list.hidden = false;
  section.querySelector("[data-similar-empty]").hidden = true;
}

for (const section of document.querySelectorAll("[data-similar-index]")) {
  showSimilarArticles(section).catch(() => {
    section.querySelector("[data-similar-empty]").textContent = "Article suggestions are temporarily unavailable.";
  });
}

const doiRow = document.querySelector(".article-reader .reader-doi");
const articleTitle = document.querySelector('meta[name="citation_title"]')?.content.trim();
const articleDoi = document.querySelector('meta[name="citation_doi"]')?.content.trim();

if (doiRow && (articleTitle || articleDoi)) {
  const query = articleTitle ? '"' + articleTitle.replaceAll('"', "") + '"' : articleDoi;
  const scholarLink = document.createElement("a");
  scholarLink.className = "scholar-search-link";
  scholarLink.href = "https://scholar.google.com/scholar?q=" + encodeURIComponent(query);
  scholarLink.target = "_blank";
  scholarLink.rel = "noopener noreferrer";
  scholarLink.textContent = "Search on Google Scholar";
  doiRow.append(scholarLink);
}

// Refresh AJHAL favicon across archive, issue and article readers.
if (document.body.classList.contains("theme-ajhal")) {
  const icon = document.querySelector('link[rel="icon"]');
  const script = document.querySelector('script[src$="article-reader.js"]');
  if (icon && script) {
    icon.href = new URL("../ajhal/favicon.png?v=20261216", script.src).href;
    icon.type = "image/png";
    icon.sizes = "48x48";
  }
}

{
  const journals = ["gdeb", "apjee", "ajhal", "abcjar"];
  const journal = journals.find((name) => document.body.classList.contains("theme-" + name));
  const paper = document.querySelector(".reader-paper");

  if (journal && paper) {
    const imageUrl = new URL("../" + journal + "/journal-cover.webp", document.currentScript.src);
    const image = () => {
      const cover = document.createElement("img");
      cover.src = imageUrl.href;
      cover.alt = journal.toUpperCase() + " journal cover";
      cover.width = 720;
      cover.height = 1080;
      cover.loading = "lazy";
      return cover;
    };

    const volumeLinks = paper.querySelectorAll('.archive-year-grid a[href$=".html"]');
    const articleVolume = document.querySelector('.breadcrumbs a[href*="/archives/"][href*=".html"], .breadcrumbs a[href*="/issues/"][href*=".html"]');

    for (const link of volumeLinks) {
      const thumbnail = image();
      thumbnail.alt = "";
      thumbnail.className = "archive-cover-thumbnail";
      link.prepend(thumbnail);
    }

    if (!volumeLinks.length && (articleVolume || paper.querySelector(".archive-volume-contents, .archive-contents-table, .archive-grid-heading"))) {
      const cover = image();
      if (articleVolume) {
        const sidebar = document.createElement("aside");
        sidebar.className = "reader-cover-sidebar";
        const link = document.createElement("a");
        link.href = articleVolume.href;
        link.setAttribute("aria-label", "Browse " + articleVolume.textContent.trim());
        link.append(cover);
        sidebar.append(link);
        const articleLinks = journal === "abcjar" && paper.querySelector(".reader-doi");
        if (articleLinks) {
          const toolsRow = document.createElement("div");
          toolsRow.className = "reader-article-tools";
          articleLinks.before(toolsRow);
          toolsRow.append(articleLinks, sidebar);
        } else {
          paper.prepend(sidebar);
        }
      } else {
        cover.className = "reader-volume-cover";
        paper.querySelector(".reader-heading")?.after(cover);
      }
    }
  }
}


// Add the academy navigation above the journal's own reader navigation.
if (!document.querySelector("[data-site-header]")) {
  const academyHeader = document.createElement("header");
  academyHeader.setAttribute("data-site-header", "");
  document.body.prepend(academyHeader);

  const siteScript = document.createElement("script");
  siteScript.src = new URL("../../script.js", document.currentScript.src).href;
  document.head.append(siteScript);
}

{
  const references = [...document.querySelectorAll("h2")].find(
    heading => heading.textContent.trim() === "References"
  );
  if (references && !document.getElementById("references")) {
    references.id = "references";
    if (location.hash === "#references") references.scrollIntoView();
  }
}

// Add article resources when the publisher has recorded their destinations.
const pdfButton = document.querySelector(".article-reader a.reader-pdf");
if (pdfButton && articleTitle) {
  const siteRoot = new URL("../../", document.currentScript.src);
  const articleUrl = new URL(location.href);
  const articlePath = articleUrl.pathname.slice(siteRoot.pathname.length)
    .replace(/index\.html$/, "").replace(/\/?$/, "/");
  const resourcesUrl = new URL("article-resources.json", document.currentScript.src);

  fetch(resourcesUrl).then((response) => {
    if (!response.ok) return null;
    return response.json();
  }).then((resources) => {
    const record = resources?.[articlePath];
    if (!record) return;

    if (doiRow && /^[1-9][0-9]*$/.test(record.zenodoRecord)) {
      const zenodo = document.createElement("a");
      zenodo.className = "scholar-search-link";
      zenodo.href = "https://zenodo.org/records/" + record.zenodoRecord;
      zenodo.target = "_blank";
      zenodo.rel = "noopener noreferrer";
      zenodo.textContent = "View on Zenodo";
      doiRow.insertBefore(zenodo, doiRow.querySelector(".reader-wayback"));
    }

    if (typeof record.certificate === "string" &&
        /^journals\/(abcjar|ajhal|apjee|gdeb)\/certificates\/[A-Za-z0-9_-]+\.pdf$/.test(record.certificate) &&
        !document.querySelector(".reader-certificate")) {
      const certificate = document.createElement("a");
      certificate.className = "reader-pdf reader-certificate";
      const certificateUrl = new URL(record.certificate, siteRoot);
      certificateUrl.searchParams.set("v", "doi-icon");
      certificate.href = certificateUrl.href;
      certificate.target = "_blank";
      certificate.rel = "noopener";
      certificate.textContent = "Download Certificate";
      pdfButton.after(" ", certificate);
    }
  }).catch(() => {
    // The article and its existing links remain available without optional resources.
  });
}


// Automatic PDF download tracking via the Cloudflare Worker.
{
  const articleId = location.pathname.split('/').filter(Boolean).pop();
  const history = document.querySelector(".download-history");
  const tracker = "https://abcra-download-statistics.abcreorg.workers.dev";
  const formatMonth = (month) => month;
  async function refreshDownloadHistory() {
    if (!articleId || !history) return;
    const response = await fetch(tracker + "/stats/" + encodeURIComponent(articleId), { cache: "no-store" });
    if (!response.ok) return;
    const data = await response.json();
    const months = data.months || {};
    const keys = Object.keys(months).sort();
    if (!keys.length) keys.push(new Date().toISOString().slice(0, 7));
    history.replaceChildren(...keys.map((month) => {
      const item = document.createElement("li");
      const time = document.createElement("time");
      time.dateTime = month;
      time.textContent = formatMonth(month);
      const progress = document.createElement("progress");
      progress.value = Number(months[month] || 0);
      progress.max = Math.max(1, progress.value);
      progress.setAttribute("aria-label", "Downloads in " + month);
      const count = document.createElement("span");
      count.textContent = String(Number(months[month] || 0));
      item.append(time, progress, count);
      return item;
    }));
  }
  const pdf = document.querySelector('a.reader-pdf[href*="article.pdf"]');
  if (pdf && articleId) {
    pdf.addEventListener("click", () => {
      fetch(tracker + "/event", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: articleId }),
        keepalive: true
      }).then(() => setTimeout(refreshDownloadHistory, 1500)).catch(() => {});
    }, { capture: true });
  }
  refreshDownloadHistory().catch(() => {});
  window.setInterval(() => refreshDownloadHistory().catch(() => {}), 300000);
}
{
  const citation = document.querySelector(".article-reader .citation");
  const title = document.querySelector('meta[name="citation_title"]')?.content.trim();

  if (citation && title) {
    const articleUrl = new URL(
      document.querySelector('link[rel="canonical"]')?.href ||
        document.querySelector('meta[name="citation_abstract_html_url"]')?.content ||
        location.pathname,
      location.href
    );
    articleUrl.search = "";
    articleUrl.hash = "";
    const url = encodeURIComponent(articleUrl.href);
    const subject = encodeURIComponent(title);
    const message = encodeURIComponent(title + "\n" + articleUrl.href);

    const menu = document.createElement("details");
    menu.className = "article-share";
    const summary = document.createElement("summary");
    summary.textContent = "Share article";
    const options = document.createElement("ul");
    options.className = "article-share-options";

    for (const [label, href] of [
      ["WhatsApp", "https://wa.me/?text=" + message],
      ["Facebook", "https://www.facebook.com/sharer/sharer.php?u=" + url],
      ["X (Twitter)", "https://twitter.com/intent/tweet?url=" + url + "&text=" + subject],
      ["LinkedIn", "https://www.linkedin.com/sharing/share-offsite/?url=" + url],
      ["Telegram", "https://t.me/share/url?url=" + url + "&text=" + subject],
      ["Email", "mailto:?subject=" + subject + "&body=" + message],
    ]) {
      const item = document.createElement("li");
      const link = document.createElement("a");
      link.textContent = label;
      link.href = href;
      if (link.protocol === "https:") {
        link.target = "_blank";
        link.rel = "noopener noreferrer";
      }
      item.append(link);
      options.append(item);
    }

    const copyItem = document.createElement("li");
    const copy = document.createElement("button");
    copy.type = "button";
    copy.textContent = "Copy link";
    const status = document.createElement("span");
    status.setAttribute("role", "status");
    const fallback = document.createElement("input");
    fallback.type = "url";
    fallback.readOnly = true;
    fallback.value = articleUrl.href;
    fallback.setAttribute("aria-label", "Article URL");
    fallback.hidden = true;
    copy.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(articleUrl.href);
        fallback.hidden = true;
        status.textContent = "Link copied.";
      } catch {
        fallback.hidden = false;
        fallback.select();
        status.textContent = "Copy the selected link.";
      }
    });
    copyItem.append(copy);
    options.append(copyItem);
    menu.append(summary, options, fallback, status);
    if (navigator.share) {
      const nativeItem = document.createElement("li");
      const native = document.createElement("button");
      native.type = "button";
      native.textContent = "More apps";
      native.addEventListener("click", async () => {
        try {
          await navigator.share({ title, url: articleUrl.href });
        } catch (error) {
          if (error.name !== "AbortError") status.textContent = "Choose a sharing option above.";
        }
      });
      nativeItem.append(native);
      options.append(nativeItem);
    }

    menu.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && menu.open) {
        menu.open = false;
        summary.focus();
      }
    });
    document.addEventListener("click", (event) => {
      if (!menu.contains(event.target)) menu.open = false;
    });

    const copyCitation = citation.querySelector(".copy-citation");
    if (copyCitation) copyCitation.after(" ", menu);
    else citation.append(menu);
  }
}
