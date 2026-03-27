import React from "react";

/**
 * Catches React render errors so the tab is not a blank screen.
 */
export class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, err: null };
  }

  static getDerivedStateFromError(err) {
    return { hasError: true, err };
  }

  componentDidCatch(err, info) {
    console.error("React error:", err, info);
  }

  render() {
    if (this.state.hasError) {
      const msg = this.state.err ? String(this.state.err.message || this.state.err) : "Unknown error";
      return (
        <div
          style={{
            padding: 24,
            fontFamily: "system-ui, sans-serif",
            background: "#1a1030",
            color: "#fff",
            minHeight: "100vh",
          }}
        >
          <h1 style={{ marginTop: 0 }}>UI crashed</h1>
          <p>Open the browser developer tools (F12) → Console for details.</p>
          <pre
            style={{
              background: "#0003",
              padding: 12,
              borderRadius: 8,
              overflow: "auto",
            }}
          >
            {msg}
          </pre>
        </div>
      );
    }
    return this.props.children;
  }
}
