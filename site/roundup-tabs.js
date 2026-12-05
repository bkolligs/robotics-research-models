(() => {
  const tabs = [...document.querySelectorAll("[data-panel]")];

  function selectTab(panel, updateUrl) {
    for (const tab of tabs) {
      const selected = tab.dataset.panel === panel;
      tab.classList.toggle("on", selected);
      tab.setAttribute("aria-selected", selected);
      tab.tabIndex = selected ? 0 : -1;
      document.getElementById(tab.getAttribute("aria-controls")).hidden = !selected;
    }
    if (updateUrl) history.pushState(null, "", `#${panel}`);
  }

  function openFromHash() {
    const hash = location.hash.slice(1);
    selectTab(hash === "datasets" || hash.startsWith("dataset-") ? "datasets" : "policy", false);
  }

  for (const [index, tab] of tabs.entries()) {
    tab.addEventListener("click", () => selectTab(tab.dataset.panel, true));
    tab.addEventListener("keydown", (event) => {
      const targetIndex = {
        ArrowLeft: (index + tabs.length - 1) % tabs.length,
        ArrowRight: (index + 1) % tabs.length,
        Home: 0,
        End: tabs.length - 1,
      }[event.key];
      if (targetIndex === undefined) return;
      event.preventDefault();
      const target = tabs[targetIndex];
      selectTab(target.dataset.panel, true);
      target.focus();
    });
  }

  openFromHash();
  window.addEventListener("hashchange", openFromHash);
})();
