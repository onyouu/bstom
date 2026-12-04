import { element as el, Button } from "./ui.js";
function Header(host) {
  const menu = Button("\u2630", { variant: "icon-button mobile-menu", title: "\uD504\uB85C\uC81D\uD2B8 \uBA54\uB274 \uC5F4\uAE30" });
  menu.id = "sidebarToggle";
  menu.setAttribute("aria-expanded", "false");
  menu.setAttribute("aria-controls", "leftSidebar");
  const brand = el("a", "brand", "bstom");
  brand.href = "#home";
  brand.setAttribute("aria-label", "Bstom \uD648");
  const dot = el("span", "brand-dot");
  dot.setAttribute("aria-hidden", "true");
  brand.append(dot);
  const nav = el("nav");
  nav.setAttribute("aria-label", "\uC8FC \uBA54\uB274");
  for (const [route, label] of [["home", "Brainstorm"], ["vault", "Ideas"], ["history", "Library"], ["profile", "Profile"]]) {
    const link = el("a", "", label);
    link.href = "#" + route;
    link.dataset.nav = route;
    if (route === "vault") {
      const count = el("span", "", "0");
      count.id = "vaultCount";
      link.append(" ", count);
    }
    nav.append(link);
  }
  const profile = el("a", "profile-link");
  profile.href = "#profile";
  profile.setAttribute("aria-label", "\uD504\uB85C\uD544");
  const initial = el("span", "", "\uB098");
  initial.id = "profileInitial";
  profile.append(initial);
  host.replaceChildren(menu, brand, nav, profile);
  return { node: host, menu, nav, profile };
}
function ProjectSidebar({ projects, activeProject, sessions, sessionProjects, currentId, onProject, onSession }) {
  const projectsHost = document.getElementById("projectList"), sessionHost = document.getElementById("sidebarSessions");
  projectsHost.replaceChildren(...projects.map((project) => {
    const b = Button(project.name, { variant: "sidebar-row project-row", onClick: () => onProject(project.id) });
    b.classList.toggle("selected", project.id === activeProject);
    b.setAttribute("aria-pressed", String(project.id === activeProject));
    b.prepend(el("span", "project-dot", ""));
    return b;
  }));
  const rows = sessions.filter((s) => (sessionProjects[s.id] || "default") === activeProject);
  sessionHost.replaceChildren(...rows.slice(0, 8).map((s) => sessionRow(s)));
  if (!rows.length) sessionHost.append(el("p", "small muted sidebar-empty", "\uC774 \uD504\uB85C\uC81D\uD2B8\uC758 \uCCAB \uD14C\uC774\uBE14\uC744 \uC5F4\uC5B4 \uBCF4\uC138\uC694."));
  document.getElementById("recentSessions").replaceChildren(...sessions.slice(0, 5).map((s) => sessionRow(s)));
  function sessionRow(s) {
    const button = Button(s.topic, { variant: "sidebar-row session-row", onClick: () => onSession(s.id) });
    button.title = s.topic;
    button.classList.toggle("selected", s.id === currentId);
    if (s.id === currentId) button.setAttribute("aria-current", "true");
    button.prepend(el("span", "session-dot", ""));
    return button;
  }
}
function SidebarDrawer(button, sidebar, scrim, close) {
  function set(open, focus = true) {
    document.body.dataset.sidebar = String(open);
    sidebar.inert = !open && matchMedia("(max-width:760px)").matches;
    scrim.hidden = !open;
    button.setAttribute("aria-expanded", String(open));
    if (focus) (open ? close : button).focus();
  }
  button.onclick = () => set(document.body.dataset.sidebar !== "true");
  close.onclick = () => set(false);
  scrim.onclick = () => set(false);
  const media = matchMedia("(max-width:760px)");
  media.addEventListener("change", () => set(false, false));
  set(false, false);
  sidebar.addEventListener("keydown", (event) => {
    if (event.key !== "Tab" || !media.matches || document.body.dataset.sidebar !== "true") return;
    const controls = [...sidebar.querySelectorAll("button,a")].filter((n) => n.getClientRects().length && !n.disabled);
    const first = controls[0], last = controls.at(-1);
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last?.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first?.focus();
    }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && document.body.dataset.sidebar === "true") {
      set(false);
    }
  });
  return { set };
}
export {
  Header,
  ProjectSidebar,
  SidebarDrawer
};
