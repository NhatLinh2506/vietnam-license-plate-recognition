import { Moon, Sun } from "lucide-react";

export default function ThemeToggle({ theme, onToggle }) {
  const dark = theme === "dark";
  const label = dark ? "Bật chế độ sáng" : "Bật chế độ tối";
  const Icon = dark ? Sun : Moon;

  return (
    <button className="ui-button theme-toggle" type="button" title={label} onClick={onToggle}>
      <Icon size={17} aria-hidden="true" /> {label}
    </button>
  );
}
