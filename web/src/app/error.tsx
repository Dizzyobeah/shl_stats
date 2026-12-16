"use client";

export default function Error({ reset }: { error: Error; reset: () => void }) {
  return (
    <>
      <h1>Something went wrong</h1>
      <p className="caption">The statistics could not be read just now.</p>
      <button type="button" className="pill on" onClick={reset}>Try again</button>
    </>
  );
}
