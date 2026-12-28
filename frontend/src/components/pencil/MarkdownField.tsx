import { useEffect, useRef } from "react";

import "@/admin-editor/editor.css";
import { createEditor } from "@/admin-editor/editor";

interface MarkdownFieldProps {
  value: string;
  onChange: (value: string) => void;
}

/** The text editor of the admin, for the pencil. Pictures and the helper with AI are only in the admin. */
const MarkdownField = ({ value, onChange }: MarkdownFieldProps) => {
  const area = useRef<HTMLTextAreaElement>(null);
  const changed = useRef(onChange);
  changed.current = onChange;

  useEffect(() => {
    const field = area.current;
    if (!field) return undefined;
    const box = field.parentElement;
    const listen = () => changed.current(field.value);
    field.addEventListener("input", listen);
    const editor = createEditor(field, { label: "Текст", rows: 10 });
    editor.focus();
    return () => {
      field.removeEventListener("input", listen);
      editor.destroy();
      box?.replaceChildren(field); // React takes away what it has put
    };
  }, []);

  // Read once: from here on the editor holds the text.
  return <div className="max-h-[60dvh] overflow-y-auto"><textarea ref={area} defaultValue={value} aria-label="Текст" /></div>;
};

export default MarkdownField;
