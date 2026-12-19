import React from "react";

/** Last-resort boundary: a panel crash must never leave a blank black page. */
export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }
  static getDerivedStateFromError(error) {
    return { error };
  }
  componentDidCatch(error, info) {
    console.error("MNQ dashboard render error:", error, info);
  }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="min-h-screen bg-[#0A0A0A] flex items-center justify-center px-4" data-testid="app-error-boundary">
        <div className="text-center max-w-md">
          <h1 className="text-lg font-black text-white mb-2">MNQ SCALP STACKS</h1>
          <p className="text-sm text-zinc-400 mb-4">
            Something failed while loading this screen. Your paper account is
            unaffected. Reload to try again.
          </p>
          <button
            onClick={() => window.location.reload()}
            className="px-4 py-2 bg-[#007AFF] text-white text-sm font-bold rounded-sm"
          >
            Reload dashboard
          </button>
        </div>
      </div>
    );
  }
}
