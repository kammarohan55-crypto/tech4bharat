import { Component, type ReactNode } from "react";

// Last line of defence: if one screen fails to draw, the farmer sees a short message and a reload button
// instead of a blank page, and the bottom tabs keep working. Errors are still reported to the console.
export class ScreenGuard extends Component<{ message: string; reload: string; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: unknown) {
    console.error("screen failed to draw", error);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <section role="alert" className="rounded-3xl bg-white p-5 text-sm text-stone-800 shadow-sm ring-1 ring-amber-200">
        <p>{this.props.message}</p>
        <button type="button" onClick={() => window.location.reload()}
          className="mt-3 min-h-11 rounded-xl bg-leaf-900 px-4 font-semibold text-white">
          {this.props.reload}
        </button>
      </section>
    );
  }
}
