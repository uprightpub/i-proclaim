{
  const script = document.currentScript;
  const site = new URL("../../", script.src);
  const section = document.querySelector("[data-article-journal]");
  const buttons = [...section.querySelectorAll("[data-ranking]")];
  const note = section.querySelector("[data-ranking-note]");
  const list = section.querySelector("[data-article-list]");
  const snapshot = new URL("article-lists.json", script.src);
  // A commit made by the scheduled workflow does not trigger branch-based Pages.
  const refreshed = "https://raw.githubusercontent.com/uprightpub/i-proclaim/main/journals/assets/article-lists.json";

  function element(tag, content) {
    const node = document.createElement(tag);
    node.textContent = content;
    return node;
  }

  function link(label, href) {
    const node = element("a", label);
    node.href = href;
    node.target = "_blank";
    node.rel = "noopener";
    return node;
  }

  function articleRow(article, ranking) {
    const row = document.createElement("li");
    const url = new URL(article.url.replace(/^\//, ""), site);
    const title = document.createElement("h3");
    title.append(link(article.title, url));
    const metadata = [article.authors, article.date];
    if (ranking === "cited") metadata.push(`${article.citations} citations`);
    if (ranking === "read") metadata.push(`${article.downloads} downloads through ${article.downloadThrough}`);
    const links = document.createElement("div");
    links.className = "article-list-links";
    if (article.abstract) {
      const abstract = document.createElement("details");
      abstract.append(element("summary", "Abstract"), element("p", article.abstract));
      row.append(abstract);
    }
    if (article.pdf) links.append(link("PDF", article.pdf));
    if (article.references) links.append(link("References", new URL("#references", url)));
    row.prepend(title, element("p", metadata.filter(Boolean).join(" · ")));
    row.append(links);
    return row;
  }

  async function getData(url) {
    const response = await fetch(url, { signal: AbortSignal.timeout(5000) });
    if (!response.ok) throw new Error("Article rankings unavailable");
    const data = await response.json();
    if (!data[section.dataset.articleJournal]) throw new Error("Journal rankings unavailable");
    return data;
  }

  getData(refreshed).catch(() => getData(snapshot)).then(data => {
    const journal = data[section.dataset.articleJournal];
    const notes = {
      recent: "Newest articles by publication date",
      cited: `Ranked by Crossref citation count · Updated ${data.updated}`,
      read: "Ranked by recorded PDF downloads from the former OJS site",
    };
    function show(ranking) {
      for (const button of buttons) {
        button.setAttribute("aria-pressed", String(button.dataset.ranking === ranking));
      }
      note.textContent = journal[ranking].length ? notes[ranking] : "Download data is unavailable for this journal.";
      list.replaceChildren(...journal[ranking].map(article => articleRow(article, ranking)));
    }
    for (const button of buttons) {
      button.addEventListener("click", () => show(button.dataset.ranking));
      button.disabled = false;
    }
    show("recent");
  }).catch(() => {
    note.textContent = "Article lists are currently unavailable. Browse the archive below.";
  });
}
