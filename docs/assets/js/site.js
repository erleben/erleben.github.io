const menuButton = document.querySelector(".menu-button");
const navigation = document.querySelector(".site-navigation");

if (menuButton && navigation) {
  menuButton.addEventListener("click", () => {
    const isOpen = menuButton.getAttribute("aria-expanded") === "true";
    menuButton.setAttribute("aria-expanded", String(!isOpen));
    navigation.classList.toggle("is-open", !isOpen);
  });
}

const setupArchiveFilters = ({ list, items, search, year, type, status, empty, noun }) => {
  const archive = document.querySelector(list);
  const searchInput = document.querySelector(search);
  const yearSelect = document.querySelector(year);
  const typeSelect = type ? document.querySelector(type) : null;
  const statusElement = document.querySelector(status);
  const emptyState = document.querySelector(empty);

  if (!archive || !searchInput || !yearSelect || !statusElement || !emptyState || (type && !typeSelect)) return;

  const cards = [...archive.querySelectorAll(items)];

  const filterArchive = () => {
    const query = searchInput.value.trim().toLocaleLowerCase();
    const selectedYear = yearSelect.value;
    const selectedType = typeSelect?.value ?? "";
    let visible = 0;

    cards.forEach((card) => {
      const matchesQuery = !query || card.dataset.search.includes(query);
      const matchesYear = !selectedYear || card.dataset.year === selectedYear;
      const matchesType = !selectedType || card.dataset.type === selectedType;
      const show = matchesQuery && matchesYear && matchesType;
      card.hidden = !show;
      visible += show ? 1 : 0;
    });

    statusElement.textContent = visible === cards.length ? `Showing all ${visible} ${noun}` : `Showing ${visible} of ${cards.length} ${noun}`;
    emptyState.hidden = visible !== 0;
  };

  searchInput.addEventListener("input", filterArchive);
  yearSelect.addEventListener("change", filterArchive);
  typeSelect?.addEventListener("change", filterArchive);
};

setupArchiveFilters({
  list: "#publication-list",
  items: ".publication-card",
  search: "#publication-search",
  year: "#publication-year",
  status: "#publication-status",
  empty: "#publication-empty",
  noun: "works",
});

setupArchiveFilters({
  list: "#activity-list",
  items: ".activity-card",
  search: "#activity-search",
  year: "#activity-year",
  type: "#activity-type",
  status: "#activity-status",
  empty: "#activity-empty",
  noun: "activities",
});
