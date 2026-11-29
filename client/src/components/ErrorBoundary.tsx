import { Component, useEffect, useRef, type ErrorInfo, type ReactNode } from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";

interface ErrorBoundaryProps {
  /** What to show instead of the children; `reset` tries them again. */
  fallback: (error: Error, reset: () => void) => ReactNode;
  /** If one of these values changes while the fallback is shown, the children are tried again. */
  resetKeys?: readonly unknown[];
  /** Name for the console: "app", "view overview", ... */
  label: string;
  children: ReactNode;
}

interface ErrorBoundaryState {
  error: Error | null;
}

const sameKeys = (a: readonly unknown[] = [], b: readonly unknown[] = []) =>
  a.length === b.length && a.every((value, i) => Object.is(value, b[i]));

/**
 * Catches an error thrown while rendering the children and shows the fallback
 * instead of an empty window. It does not catch errors in event handlers or
 * asynchronous code: those have their own `catch`.
 */
export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { error: null };

  static getDerivedStateFromError(value: unknown): ErrorBoundaryState {
    // Something other than an Error can be thrown (`throw "text"`).
    return { error: value instanceof Error ? value : new Error(String(value)) };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    // The details for whoever has a console; the fallback shows the message.
    console.error(`Render error (${this.props.label}):`, error, info.componentStack);
  }

  componentDidUpdate(prev: ErrorBoundaryProps): void {
    if (this.state.error && !sameKeys(prev.resetKeys, this.props.resetKeys)) this.reset();
  }

  reset = (): void => {
    this.setState({ error: null });
  };

  render(): ReactNode {
    return this.state.error ? this.props.fallback(this.state.error, this.reset) : this.props.children;
  }
}

function reload() {
  window.location.reload();
}

/** The error as the user can copy it: no stack, which stays in the console. */
function TechnicalDetails({ error }: { error: Error }) {
  return (
    <details className="mt-6 w-full max-w-full text-left text-sm text-muted-foreground">
      <summary className="cursor-pointer">Technical details</summary>
      <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap break-words rounded-md bg-muted p-3 text-xs select-text">
        {`${error.name}: ${error.message}`}
      </pre>
    </details>
  );
}

/** Full-page fallback, for an error outside the views. Takes the focus: what had it is gone. */
export function PageErrorFallback({ error }: { error: Error }) {
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => title.current?.focus(), []);
  return (
    <div className="min-h-screen bg-background text-foreground flex items-center justify-center p-4">
      <div
        role="alert"
        data-testid="error-page"
        className="flex max-w-2xl flex-col items-center justify-center rounded-3xl border border-destructive/40 bg-card/50 p-12 text-center"
      >
        <AlertTriangle className="mb-4 h-12 w-12 text-destructive" />
        <h3 ref={title} tabIndex={-1} className="mb-2 text-2xl font-extrabold tracking-tight outline-none">
          Something went wrong
        </h3>
        <p className="mb-6 max-w-full break-words text-muted-foreground">
          FitStats ran into an unexpected problem and could not show this page. Reload to start again.
        </p>
        <Button onClick={reload}>
          <RefreshCw className="mr-2 h-4 w-4" />
          Reload
        </Button>
        <TechnicalDetails error={error} />
      </div>
    </div>
  );
}

/**
 * Fallback for one view. The header, the sidebar and the other views still work.
 * Takes the focus only if it was lost, so a click on the sidebar keeps it there.
 */
export function ViewErrorFallback({ error, reset }: { error: Error; reset: () => void }) {
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    const active = document.activeElement;
    if (!active || active === document.body) title.current?.focus();
  }, []);
  return (
    <div
      role="alert"
      data-testid="error-view"
      className="mx-auto my-12 flex max-w-2xl flex-col items-center justify-center rounded-3xl border border-destructive/40 bg-card/50 p-12 text-center"
    >
      <AlertTriangle className="mb-4 h-12 w-12 text-destructive" />
      <h3 ref={title} tabIndex={-1} className="mb-2 text-2xl font-extrabold tracking-tight outline-none">
        This view could not be displayed
      </h3>
      <p className="mb-6 max-w-full break-words text-muted-foreground">
        An unexpected problem stopped this view. The other views still work. Try again, or reload
        FitStats if it keeps happening.
      </p>
      <div className="flex flex-wrap justify-center gap-3">
        <Button onClick={reset}>
          <RefreshCw className="mr-2 h-4 w-4" />
          Try again
        </Button>
        <Button variant="outline" onClick={reload}>
          Reload
        </Button>
      </div>
      <TechnicalDetails error={error} />
    </div>
  );
}
