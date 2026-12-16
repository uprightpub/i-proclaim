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
