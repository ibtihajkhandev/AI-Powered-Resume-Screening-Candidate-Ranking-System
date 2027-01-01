import { Link } from "react-router-dom";

import { buttonVariants } from "@/components/ui/button";
import { ResumeWorkspace } from "@/components/ResumeWorkspace";

export function CandidateDashboard() {
  return (
    <ResumeWorkspace
      role="candidate"
      headerAction={
        <Link
          className={`${buttonVariants()} min-h-10 w-full sm:w-auto`}
          to="/interview"
        >
          Start interview practice
        </Link>
      }
    />
  );
}
