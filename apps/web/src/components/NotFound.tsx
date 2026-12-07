import { Link } from "react-router";

export function NotFound() {
  return (
    <div className="space-y-3 py-10">
      <h1 className="text-3xl font-semibold">Nothing at this address</h1>
      <Link to="/" className="font-semibold underline">
        Go to the home feed
      </Link>
    </div>
  );
}
