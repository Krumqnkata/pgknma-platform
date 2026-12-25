import { Component, type ErrorInfo, type ReactNode } from "react";

interface SafePartProps {
  children: ReactNode;
  /** Shown in place of the part that did not load. */
  fallback?: ReactNode;
}

/** A part of the page that can be missing: when it breaks, the rest of the site stays. */
class SafePart extends Component<SafePartProps, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Част от страницата не се зареди:", error, info);
  }

  render() {
    return this.state.failed ? this.props.fallback ?? null : this.props.children;
  }
}

export default SafePart;
