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
