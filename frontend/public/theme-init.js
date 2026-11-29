(function () {
  try {
    var root = document.documentElement;
    var savedTheme = window.localStorage ? window.localStorage.getItem("jarvis-theme") : null;
    var theme = savedTheme === "day" || savedTheme === "night"
      ? savedTheme
      : (savedTheme === "system" && window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches ? "day" : "night");
    var savedAccent = window.localStorage ? window.localStorage.getItem("jarvis-accent") : null;
    var accent = savedAccent === "volt" || savedAccent === "bone" || savedAccent === "peach" || savedAccent === "mint" ? savedAccent : "volt";
    root.setAttribute("data-theme", theme);
    root.setAttribute("data-accent", accent);
  } catch (e) {
    document.documentElement.setAttribute("data-theme", "night");
    document.documentElement.setAttribute("data-accent", "volt");
  }
})();
