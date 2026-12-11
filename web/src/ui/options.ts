/** A row of toggle buttons where exactly one is chosen (field of view, distance, units). */

export interface Option<T> {
  value: T;
  label: string;
}

export class OptionGroup<T> {
  private buttons: { value: T; button: HTMLButtonElement }[] = [];

  constructor(
    private readonly host: HTMLElement,
    private readonly onChoose: (value: T) => void,
  ) {}

  render(options: readonly Option<T>[], chosen: T): void {
    this.buttons = options.map(({ value, label }) => {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = label;
      button.addEventListener("click", () => {
        this.select(value);
        this.onChoose(value);
      });
      return { value, button };
    });
    this.host.replaceChildren(...this.buttons.map((b) => b.button));
    this.select(chosen);
  }

  select(chosen: T): void {
    for (const { value, button } of this.buttons) {
      const on = value === chosen;
      button.className = on ? "btn-sm soft" : "btn-sm";
      button.setAttribute("aria-pressed", String(on));
    }
  }
}
