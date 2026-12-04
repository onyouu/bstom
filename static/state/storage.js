export const STORAGE_KEY = 'bstom.ui.v1'; // Keep the existing key and original records.
export function normalizeSaved(raw) {
  const saved = {ideas: [], name: '나', activeId: null, projects: [{id:'default', name:'내 테이블'}],
    activeProject: 'default', sessionProjects: {}, notes: {}, inspectorOpen: true, inspectorTab: 'flow'};
  if (!raw || typeof raw !== 'object') return saved;
  if (Array.isArray(raw.ideas)) saved.ideas = raw.ideas.filter(x => x && typeof x.text === 'string' && typeof x.key === 'string' && typeof x.sessionId === 'string');
  if (typeof raw.name === 'string') saved.name = raw.name.slice(0,24);
  if (typeof raw.activeId === 'string') saved.activeId = raw.activeId;
  if (Array.isArray(raw.projects)) {
    const projects = raw.projects.filter(p => p && typeof p.id === 'string' && typeof p.name === 'string')
      .map(p => ({id:p.id, name:p.name.slice(0,40)}));
    saved.projects.push(...projects.filter(p => p.id !== 'default' && p.name.trim()));
  }
  if (saved.projects.some(p => p.id === raw.activeProject)) saved.activeProject = raw.activeProject;
  for (const [id, project] of Object.entries(raw.sessionProjects || {})) {
    if (typeof project === 'string' && saved.projects.some(p => p.id === project)) saved.sessionProjects[id] = project;
  }
  for (const [id, note] of Object.entries(raw.notes || {})) {
    if (typeof note === 'string') saved.notes[id] = note.slice(0,12000);
  }
  if (typeof raw.inspectorOpen === 'boolean') saved.inspectorOpen = raw.inspectorOpen;
  if (['flow','ideas','notes'].includes(raw.inspectorTab)) saved.inspectorTab = raw.inspectorTab;
  return saved;
}
