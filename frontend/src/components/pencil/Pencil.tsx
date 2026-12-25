import { useContext, type KeyboardEvent, type MouseEvent, type ReactNode } from "react";

import { PencilContext, type PencilText } from "@/contexts/pencil-context";
import { isPreviewFrame } from "@/lib/preview-frame";
import { cn } from "@/lib/utils";

interface PencilProps extends PencilText {
  children: ReactNode;
  /** For a whole article instead of a line of text. */
  block?: boolean;
}

/** Around a text that the staff may change on the spot. For everybody else it adds nothing. */
export const Pencil = ({ children, block = false, ...text }: PencilProps) => {
  const { on, may, open } = useContext(PencilContext);
  // Next to a form of the admin the page scrolls to the text that is being written there.
  if (isPreviewFrame) return <span data-place={`${text.target.replace(/^content:/, "")}/${text.path.join("/").replace("//", "/")}`}>{children}</span>;
  if (!on || !may(text.target)) return <>{children}</>;

  // The text can stand in a link or a button; with the pencil it must not lead anywhere.
  const change = (event: MouseEvent | KeyboardEvent) => {
    event.preventDefault();
    event.stopPropagation();
    open(text);
  };
  const Tag = block ? "div" : "span";
  return (
    <Tag
      role="button"
      tabIndex={0}
      title="Промени този текст"
      onClickCapture={change}
      onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") change(event); }}
      className={cn("pencil-text", block && "pencil-text-block")}
    >
      {children}
    </Tag>
  );
};
