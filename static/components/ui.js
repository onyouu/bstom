// Small DOM components; text always uses textContent, including user/provider data.
export function element(tag, className = '', text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}
export function Button(label, {variant = 'secondary', onClick, pressed, title} = {}) {
  const node = element('button', variant, label);
  node.type = 'button';
  if (onClick) node.addEventListener('click', onClick);
  if (pressed !== undefined) node.setAttribute('aria-pressed', String(pressed));
  if (title) node.setAttribute('aria-label', title);
  return node;
}
export function Card(className = '') { return element('article', 'card ' + className); }
export function Input({id, label, multiline = false, placeholder = '', maxLength = 2000}) {
  const field = element('div', 'input-field'), caption = element('label', 'field-label', label);
  caption.htmlFor = id;
  const input = element(multiline ? 'textarea' : 'input');
  input.id = id; input.placeholder = placeholder; input.maxLength = maxLength;
  field.append(caption, input);
  return {field, input};
}
export function Tabs(host, items, initial, onChange) {
  host.setAttribute('role', 'tablist');
  host.setAttribute('aria-label', '세션 살펴보기');
  const buttons = items.map(item => {
    const button = Button(item.label, {variant: 'inspector-tab', onClick: () => select(item.id, true)});
    button.id = 'tab-' + item.id;
    button.setAttribute('role', 'tab');
    button.setAttribute('aria-controls', 'panel-' + item.id);
    button.dataset.tab = item.id;
    button.addEventListener('keydown', event => {
      const index = buttons.indexOf(button);
      let next;
      if (event.key === 'ArrowRight') next = (index + 1) % buttons.length;
      if (event.key === 'ArrowLeft') next = (index + buttons.length - 1) % buttons.length;
      if (event.key === 'Home') next = 0;
      if (event.key === 'End') next = buttons.length - 1;
      if (next !== undefined) { event.preventDefault(); select(items[next].id, true); }
    });
    return button;
  });
  function select(id, focus = false) {
    buttons.forEach(button => {
      const active = button.dataset.tab === id;
      button.setAttribute('aria-selected', String(active));
      button.tabIndex = active ? 0 : -1;
      if (active && focus) button.focus();
    });
    onChange(id);
  }
  host.replaceChildren(...buttons);
  select(initial);
  return {select};
}
export function Modal(dialog) {
  return {open: () => dialog.showModal(), close: () => dialog.close()};
}
