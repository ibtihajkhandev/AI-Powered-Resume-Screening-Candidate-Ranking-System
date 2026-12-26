import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { ThemeToggle } from "@/components/ThemeToggle";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  apiRequest,
  parseJobListResponse,
  type InterviewFeedback,
  type InterviewSessionDetail,
  type InterviewSessionSummary,
  type InterviewStartResponse,
  type JobListItem,
  type ManualInterviewJob,
  type ResumeListItem,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

const INTERVIEWS_QUERY_KEY = ["interviews"];

function describeError(error: unknown): string {
  return error instanceof Error ? error.message : "The request failed.";
}

function scoreColor(score: number): string {
  if (score >= 7) return "text-green-700 dark:text-green-400";
  if (score >= 4) return "text-amber-700 dark:text-amber-400";
  return "text-red-700 dark:text-red-400";
}

function scoreBadgeColor(score: number): string {
  if (score >= 7) return "bg-green-100 text-green-800 dark:bg-green-950/40 dark:text-green-300";
  if (score >= 4) return "bg-amber-100 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300";
  return "bg-red-100 text-red-800 dark:bg-red-950/40 dark:text-red-300";
}

export function InterviewPage() {
  const { accessToken, user } = useAuth();
  const queryClient = useQueryClient();
  const [jobMode, setJobMode] = useState<"existing" | "manual">("existing");
  const [jobId, setJobId] = useState("");
  const [resumeId, setResumeId] = useState("");
  const [manualJobTitle, setManualJobTitle] = useState("");
  const [manualJobDescription, setManualJobDescription] = useState("");
  const [manualRequiredSkills, setManualRequiredSkills] = useState("");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [questions, setQuestions] = useState<string[]>([]);
  const [answers, setAnswers] = useState<string[]>([]);
  const [questionIndex, setQuestionIndex] = useState(0);
  const [draftAnswer, setDraftAnswer] = useState("");
  const [feedback, setFeedback] = useState<InterviewFeedback | null>(null);
  const [pastSessionId, setPastSessionId] = useState<string | null>(null);
  const [formError, setFormError] = useState("");

  const jobsQuery = useQuery({
    queryKey: ["jobs", user?.id],
    queryFn: async () =>
      parseJobListResponse(
        await apiRequest<unknown>("/jobs", {}, accessToken ?? undefined),
      ),
    enabled: Boolean(accessToken && user?.role === "candidate"),
    staleTime: 0,
    refetchOnMount: "always",
  });
  const resumesQuery = useQuery({
    queryKey: ["resumes"],
    queryFn: () =>
      apiRequest<ResumeListItem[]>("/resumes", {}, accessToken ?? undefined),
    enabled: Boolean(accessToken),
  });
  const interviewsQuery = useQuery({
    queryKey: INTERVIEWS_QUERY_KEY,
    queryFn: () =>
      apiRequest<InterviewSessionSummary[]>(
        "/interview",
        {},
        accessToken ?? undefined,
      ),
    enabled: Boolean(accessToken),
  });
  const pastSessionQuery = useQuery({
    queryKey: ["interview", pastSessionId],
    queryFn: () => {
      if (!pastSessionId) throw new Error("The interview session was not selected.");
      return apiRequest<InterviewSessionDetail>(
        `/interview/${pastSessionId}`,
        {},
        accessToken ?? undefined,
      );
    },
    enabled: Boolean(pastSessionId && accessToken),
  });

  const availableJobs: JobListItem[] = jobsQuery.data ?? [];

  useEffect(() => {
    if (
      user?.role === "candidate" &&
      !jobsQuery.isPending &&
      !jobsQuery.isError &&
      availableJobs.length === 0
    ) {
      setJobMode("manual");
    }
  }, [
    availableJobs.length,
    jobsQuery.isError,
    jobsQuery.isPending,
    user?.role,
  ]);

  const startMutation = useMutation({
    mutationFn: () => {
      if (!accessToken) throw new Error("Your session has expired. Sign in again.");
      const requestBody: {
        resume_id: string;
        job_id?: string;
        manual_job?: ManualInterviewJob;
      } =
        jobMode === "manual"
          ? {
              resume_id: resumeId,
              manual_job: {
                title: manualJobTitle.trim(),
                description: manualJobDescription.trim(),
                required_skills: manualRequiredSkills
                  .split(",")
                  .map((skill) => skill.trim())
                  .filter(Boolean),
              },
            }
          : { resume_id: resumeId, job_id: jobId };
      return apiRequest<InterviewStartResponse>(
        "/interview/start",
        {
          method: "POST",
          body: JSON.stringify(requestBody),
        },
        accessToken,
      );
    },
    onSuccess: (result) => {
      setFormError("");
      setSessionId(result.session_id);
      setQuestions(result.questions);
      setAnswers(Array(result.questions.length).fill(""));
      setQuestionIndex(0);
      setDraftAnswer("");
      setFeedback(null);
      setPastSessionId(null);
    },
    onError: (error) => setFormError(describeError(error)),
  });

  const submitMutation = useMutation({
    mutationFn: ({ currentAnswers }: { currentAnswers: string[] }) => {
      if (!accessToken || !sessionId) {
        throw new Error("The interview session has expired. Start a new interview.");
      }
      return apiRequest<InterviewFeedback>(
        `/interview/${sessionId}/submit`,
        {
          method: "POST",
          body: JSON.stringify({ answers: currentAnswers }),
        },
        accessToken,
      );
    },
    onSuccess: async (result) => {
      setFeedback(result);
      await queryClient.invalidateQueries({ queryKey: INTERVIEWS_QUERY_KEY });
    },
    onError: (error) => setFormError(describeError(error)),
  });

  function startInterview() {
    setFormError("");
    startMutation.mutate();
  }

  function saveAnswerAndContinue() {
    const value = draftAnswer.trim();
    if (value.length < 10 || value.length > 2000) return;
    setAnswers((current) =>
      current.map((answer, index) => (index === questionIndex ? value : answer)),
    );
    setQuestionIndex((current) => current + 1);
    setDraftAnswer(answers[questionIndex + 1] ?? "");
    setFormError("");
  }

  function evaluateInterview() {
    const currentAnswers = answers.map((answer, index) =>
      index === questionIndex ? draftAnswer.trim() : answer,
    );
    if (currentAnswers.some((answer) => answer.trim().length < 10)) {
      setFormError("Answer all 8 questions with at least 10 characters each.");
      return;
    }
    setFormError("");
    submitMutation.mutate({ currentAnswers });
  }

  function openPastSession(session: InterviewSessionSummary) {
    if (!session.has_feedback) return;
    setFormError("");
    setPastSessionId(session.id);
    setFeedback(null);
    setSessionId(null);
    setQuestions([]);
  }

  function backToInterviews() {
    setPastSessionId(null);
    setSessionId(null);
    setQuestions([]);
    setAnswers([]);
    setQuestionIndex(0);
    setDraftAnswer("");
    setFeedback(null);
    setFormError("");
  }

  const showingQuestions = Boolean(sessionId && questions.length);
  const showingResults = Boolean(feedback || pastSessionId);
  const displayedFeedback = feedback ?? pastSessionQuery.data?.feedback ?? null;
  const jobSelectionValid =
    jobMode === "manual"
      ? Boolean(manualJobTitle.trim() && manualJobDescription.trim())
      : Boolean(jobId);

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-5xl flex-col px-4 py-8">
      <header className="mb-8 flex items-center justify-between border-b pb-5">
        <div>
          <Link className="text-sm font-semibold text-primary" to="/">
            Resume Match
          </Link>
          <p className="mt-1 text-sm text-muted-foreground">Interview practice</p>
        </div>
        <div className="flex items-center gap-3">
          <ThemeToggle />
          <Link className="text-sm font-medium text-primary hover:underline" to={`/${user?.role}`}>
            Back to dashboard
          </Link>
        </div>
      </header>

      {showingResults ? (
        <section>
          {pastSessionId && pastSessionQuery.isPending ? (
            <p className="text-sm text-muted-foreground">Loading interview results...</p>
          ) : pastSessionId && pastSessionQuery.isError ? (
            <p className="text-sm text-destructive" role="alert">
              {describeError(pastSessionQuery.error)}
            </p>
          ) : displayedFeedback ? (
            <InterviewResults feedback={displayedFeedback} onBack={backToInterviews} />
          ) : (
            <p className="text-sm text-muted-foreground">
              Feedback is not available for this interview.
            </p>
          )}
        </section>
      ) : showingQuestions ? (
        <section>
          <div className="mb-5 flex items-center justify-between">
            <p className="text-sm font-medium">
              Question {questionIndex + 1} of {questions.length}
            </p>
            <span className="text-sm text-muted-foreground">
              {Math.round(((questionIndex + 1) / questions.length) * 100)}%
            </span>
          </div>
          <div
            aria-label={`Question ${questionIndex + 1} of ${questions.length}`}
            aria-valuemax={questions.length}
            aria-valuemin={1}
            aria-valuenow={questionIndex + 1}
            className="mb-6 h-2 overflow-hidden rounded-full bg-secondary"
            role="progressbar"
          >
            <div
              className="h-full rounded-full bg-primary transition-all"
              style={{ width: `${((questionIndex + 1) / questions.length) * 100}%` }}
            />
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="text-xl">{questions[questionIndex]}</CardTitle>
              <CardDescription>
                Write a clear, specific answer based on your experience.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <label className="sr-only" htmlFor="interview-answer">Your answer</label>
              <textarea
                autoFocus
                className="min-h-48 w-full resize-y rounded-md border border-input bg-background px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
                id="interview-answer"
                maxLength={2000}
                minLength={10}
                onChange={(event) => setDraftAnswer(event.target.value)}
                placeholder="Type your answer (10–2000 characters)"
                value={draftAnswer}
              />
              <p className="mt-1 text-right text-xs text-muted-foreground">
                {draftAnswer.length}/2000
              </p>
              {formError && (
                <p className="mt-3 text-sm text-destructive" role="alert">{formError}</p>
              )}
              {submitMutation.isPending ? (
                <div className="mt-5 rounded-lg bg-secondary p-4 text-sm" role="status">
                  Evaluating your answers, this takes ~10s...
                </div>
              ) : questionIndex < questions.length - 1 ? (
                <Button
                  className="mt-4"
                  disabled={draftAnswer.trim().length < 10 || draftAnswer.length > 2000}
                  onClick={saveAnswerAndContinue}
                  type="button"
                >
                  Next
                </Button>
              ) : (
                <Button
                  className="mt-4"
                  disabled={draftAnswer.trim().length < 10}
                  onClick={evaluateInterview}
                  type="button"
                >
                  Evaluate my answers
                </Button>
              )}
            </CardContent>
          </Card>
        </section>
      ) : (
        <section>
          <div className="mb-7">
            <p className="mb-2 text-sm font-medium text-primary">Practice with a role</p>
            <h1 className="text-3xl font-semibold tracking-tight">Interview practice</h1>
            <p className="mt-2 text-sm text-muted-foreground">
              Answer eight role-specific questions and get constructive feedback.
            </p>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Start an interview</CardTitle>
              <CardDescription>
                Choose or describe a role and select one of your uploaded resumes.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div aria-label="Job selection mode" className="mb-4 flex flex-wrap gap-2" role="group">
                <Button
                  aria-pressed={jobMode === "existing"}
                  onClick={() => setJobMode("existing")}
                  type="button"
                  variant={jobMode === "existing" ? "default" : "outline"}
                >
                  Select existing job
                </Button>
                <Button
                  aria-pressed={jobMode === "manual"}
                  onClick={() => setJobMode("manual")}
                  type="button"
                  variant={jobMode === "manual" ? "default" : "outline"}
                >
                  Enter job manually
                </Button>
              </div>
              {availableJobs.length === 0 && !jobsQuery.isPending && !jobsQuery.isError && (
                <p className="mb-4 text-sm text-muted-foreground" role="status">
                  No posted jobs available — enter a role manually to practice.
                </p>
              )}
              <div className="grid gap-4 sm:grid-cols-2">
                {jobMode === "existing" ? (
                  <label className="space-y-2 text-sm font-medium">
                    Job
                    <select
                      className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                      onChange={(event) => setJobId(event.target.value)}
                      value={jobId}
                    >
                      <option value="">Select a job</option>
                      {availableJobs.map((job) => (
                        <option key={job.id} value={job.id}>{job.title}</option>
                      ))}
                    </select>
                  </label>
                ) : (
                  <>
                    <label className="space-y-2 text-sm font-medium">
                      Job title
                      <input
                        className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                        onChange={(event) => setManualJobTitle(event.target.value)}
                        required
                        value={manualJobTitle}
                      />
                    </label>
                    <label className="space-y-2 text-sm font-medium">
                      Required skills (comma-separated, optional)
                      <input
                        className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                        onChange={(event) => setManualRequiredSkills(event.target.value)}
                        placeholder="Python, SQL, communication"
                        value={manualRequiredSkills}
                      />
                    </label>
                    <label className="space-y-2 text-sm font-medium sm:col-span-2">
                      Job description
                      <textarea
                        className="min-h-32 w-full resize-y rounded-md border border-input bg-background px-3 py-2 text-sm"
                        onChange={(event) => setManualJobDescription(event.target.value)}
                        required
                        value={manualJobDescription}
                      />
                    </label>
                  </>
                )}
                <label className="space-y-2 text-sm font-medium">
                  Resume
                  <select
                    className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                    onChange={(event) => setResumeId(event.target.value)}
                    value={resumeId}
                  >
                    <option value="">Select a resume</option>
                    {(resumesQuery.data ?? []).map((resume) => (
                      <option key={resume.id} value={resume.id}>
                        {resume.name} — {resume.original_filename}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              {(jobsQuery.isError || resumesQuery.isError) && (
                <p className="mt-3 text-sm text-destructive" role="alert">
                  {describeError(jobsQuery.error ?? resumesQuery.error)}
                </p>
              )}
              {formError && (
                <p className="mt-3 text-sm text-destructive" role="alert">{formError}</p>
              )}
              {(resumesQuery.data?.length ?? 0) === 0 &&
                !resumesQuery.isPending &&
                !resumesQuery.isError && (
                  <p className="mt-3 text-sm text-muted-foreground">
                    Upload a resume before starting interview practice.
                  </p>
                )}
              <Button
                className="mt-5"
                disabled={
                  !jobSelectionValid ||
                  !resumeId ||
                  startMutation.isPending ||
                  jobsQuery.isPending ||
                  resumesQuery.isPending
                }
                onClick={startInterview}
                type="button"
              >
                {startMutation.isPending ? "Preparing questions..." : "Start Interview"}
              </Button>
            </CardContent>
          </Card>

          <Card className="mt-8">
            <CardHeader>
              <CardTitle>Past Interviews</CardTitle>
              <CardDescription>Your previous practice sessions and feedback.</CardDescription>
            </CardHeader>
            <CardContent>
              {interviewsQuery.isPending ? (
                <p className="text-sm text-muted-foreground">Loading interviews...</p>
              ) : interviewsQuery.isError ? (
                <div className="space-y-3" role="alert">
                  <p className="text-sm text-muted-foreground">
                    We couldn&apos;t load your past interviews right now.
                  </p>
                  <Button
                    onClick={() => void interviewsQuery.refetch()}
                    size="sm"
                    type="button"
                    variant="outline"
                  >
                    Try again
                  </Button>
                </div>
              ) : interviewsQuery.data.length === 0 ? (
                <p className="text-sm text-muted-foreground">No past interviews yet.</p>
              ) : (
                <ul className="divide-y">
                  {interviewsQuery.data.map((session) => (
                    <li
                      className="flex flex-wrap items-center justify-between gap-3 py-3"
                      key={session.id}
                    >
                      <div>
                        <p className="font-medium">{session.job_title}</p>
                        <p className="text-xs text-muted-foreground">
                          {new Date(session.created_at).toLocaleString()}
                        </p>
                      </div>
                      {session.has_feedback ? (
                        <Button
                          onClick={() => openPastSession(session)}
                          size="sm"
                          type="button"
                          variant="outline"
                        >
                          View
                        </Button>
                      ) : (
                        <span className="text-sm text-muted-foreground">Not submitted</span>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </section>
      )}
    </main>
  );
}

function InterviewResults({
  feedback,
  onBack,
}: {
  feedback: InterviewFeedback;
  onBack: () => void;
}) {
  return (
    <section>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="mb-2 text-sm font-medium text-primary">Interview results</p>
          <h1 className={`text-5xl font-bold ${scoreColor(feedback.overall.overall_score)}`}>
            {feedback.overall.overall_score.toFixed(1)}
            <span className="ml-1 text-2xl font-medium text-muted-foreground">/ 10</span>
          </h1>
        </div>
        <Button onClick={onBack} type="button" variant="outline">
          Back to Interviews
        </Button>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Summary</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm leading-6 text-muted-foreground">{feedback.overall.summary}</p>
        </CardContent>
      </Card>

      <div className="mt-5 grid gap-5 md:grid-cols-2">
        <FeedbackList title="Strengths" items={feedback.overall.strengths} tone="green" />
        <FeedbackList title="Weaknesses" items={feedback.overall.weaknesses} tone="amber" />
      </div>

      <section className="mt-8 space-y-3">
        <h2 className="text-xl font-semibold">Question-by-question feedback</h2>
        {feedback.per_question.map((item, index) => (
          <details className="rounded-xl border bg-card p-4" key={`${index}-${item.question}`}>
            <summary className="flex cursor-pointer list-none flex-wrap items-center justify-between gap-3 font-medium">
              <span>Question {index + 1}: {item.question}</span>
              <span className={`rounded-full px-2.5 py-1 text-xs ${scoreBadgeColor(item.score)}`}>
                {item.score}/10
              </span>
            </summary>
            <div className="mt-4 space-y-4 border-t pt-4 text-sm">
              <div>
                <h3 className="font-semibold">Your answer</h3>
                <p className="mt-1 whitespace-pre-wrap text-muted-foreground">{item.answer}</p>
              </div>
              <div>
                <h3 className="font-semibold">Feedback</h3>
                <p className="mt-1 whitespace-pre-wrap text-muted-foreground">{item.feedback}</p>
              </div>
              <div>
                <h3 className="font-semibold">Example answer</h3>
                <p className="mt-1 whitespace-pre-wrap text-muted-foreground">{item.model_answer}</p>
              </div>
            </div>
          </details>
        ))}
      </section>
    </section>
  );
}

function FeedbackList({
  title,
  items,
  tone,
}: {
  title: string;
  items: string[];
  tone: "green" | "amber";
}) {
  const textColor =
    tone === "green"
      ? "text-green-800 dark:text-green-300"
      : "text-amber-800 dark:text-amber-300";
  return (
    <Card>
      <CardHeader><CardTitle>{title}</CardTitle></CardHeader>
      <CardContent>
        {items.length ? (
          <ul className={`list-inside list-disc space-y-2 text-sm ${textColor}`}>
            {items.map((item) => <li key={item}>{item}</li>)}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground">No items listed.</p>
        )}
      </CardContent>
    </Card>
  );
}
