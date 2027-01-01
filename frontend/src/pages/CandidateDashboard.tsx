import { Link } from "react-router-dom";

import { buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ResumeWorkspace } from "@/components/ResumeWorkspace";

export function CandidateDashboard() {
  return (
    <>
      <Card className="w-full min-w-0">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <CardHeader className="pb-0 sm:pb-6">
            <CardTitle>Interview practice</CardTitle>
            <CardDescription>
              Practice role-specific questions and get constructive feedback.
            </CardDescription>
          </CardHeader>
          <CardContent className="pt-0 sm:pt-6">
            <Link
              className={`${buttonVariants()} min-h-10 w-full sm:w-auto`}
              to="/interview"
            >
              Start interview practice
            </Link>
          </CardContent>
        </div>
      </Card>
      <ResumeWorkspace role="candidate" />
    </>
  );
}
