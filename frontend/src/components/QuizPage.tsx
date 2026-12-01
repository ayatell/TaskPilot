
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
} from 'react'

import { api, errorMessage } from '../api'

import type {
  DocumentOut,
  QuizData,
  QuizQuestion,
  SavedItem,
} from '../types'

import QuizPlayer from './QuizPlayer'

const MAX_BYTES = 10 * 1024 * 1024
const MAX_DOCUMENTS = 10
const MIN_QUESTIONS = 5
const MAX_QUESTIONS = 50


// ---------- Validate saved quizzes ----------

function parseQuiz(content: string): QuizData | null {
  try {
    const parsed = JSON.parse(content) as QuizData

    if (
      !parsed ||
      typeof parsed.title !== 'string' ||
      !Array.isArray(parsed.questions) ||
      parsed.questions.length === 0
    ) {
      return null
    }

    const validQuestions = parsed.questions.every(
      (question: QuizQuestion) =>
        question !== null &&
        typeof question.question === 'string' &&
        Array.isArray(question.options) &&
        question.options.length >= 2 &&
        question.options.every(
          (option) => typeof option === 'string',
        ) &&
        typeof question.answer === 'number' &&
        Number.isInteger(question.answer) &&
        question.answer >= 0 &&
        question.answer < question.options.length,
    )

    return validQuestions ? parsed : null

  } catch {
    return null
  }
}


export default function QuizPage() {

  // ---------- Quiz states ----------

  const [quizzes, setQuizzes] = useState<SavedItem[]>([])

  const [selectedQuiz, setSelectedQuiz] =
    useState<SavedItem | null>(null)

  const [quizData, setQuizData] =
    useState<QuizData | null>(null)

  const [questionCount, setQuestionCount] = useState(5)

  const [generating, setGenerating] = useState(false)
  const [loading, setLoading] = useState(true)

  const [error, setError] = useState('')
  const [info, setInfo] = useState('')


  // ---------- Independent PDF states ----------

  const [docs, setDocs] = useState<DocumentOut[]>([])

  const [selectedDocumentIds, setSelectedDocumentIds] =
    useState<number[]>([])

  const [uploading, setUploading] = useState(false)

  const [removingDocument, setRemovingDocument] =
    useState<number | null>(null)

  const [deletingQuiz, setDeletingQuiz] =
    useState<number | null>(null)

  const [dragging, setDragging] = useState(false)

  const fileRef = useRef<HTMLInputElement>(null)

  const busy =
    uploading ||
    generating ||
    removingDocument !== null ||
    deletingQuiz !== null

  const validQuestionCount =
    Number.isInteger(questionCount) &&
    questionCount >= MIN_QUESTIONS &&
    questionCount <= MAX_QUESTIONS


  // ---------- Load quizzes and standalone PDFs ----------

  const loadData = useCallback(async () => {
    setLoading(true)
    setError('')

    try {
      const [items, documents] = await Promise.all([
        api.library(),
        api.documents(),
      ])

      setQuizzes(
        items.filter((item) => item.kind === 'quiz'),
      )

      setDocs(documents)

      // Keep only selections that still exist.
      setSelectedDocumentIds((previous) =>
        previous.filter((id) =>
          documents.some((document) => document.id === id),
        ),
      )

    } catch (err) {
      setError(errorMessage(err))

    } finally {
      setLoading(false)
    }
  }, [])


  useEffect(() => {
    void loadData()
  }, [loadData])


  // ---------- Upload standalone PDF ----------

  const uploadPDF = async (file: File) => {
    if (busy || loading) return

    setError('')
    setInfo('')

    if (!file.name.toLowerCase().endsWith('.pdf')) {
      setError('Please select a PDF document.')
      return
    }

    if (file.size === 0) {
      setError('This PDF is empty.')
      return
    }

    if (file.size > MAX_BYTES) {
      setError('The PDF must not exceed 10 MB.')
      return
    }

    if (docs.length >= MAX_DOCUMENTS) {
      setError(
        `You can import a maximum of ${MAX_DOCUMENTS} PDFs. ` +
        'Remove a document before importing another one.',
      )
      return
    }

    setUploading(true)

    try {
      // No conversation ID is provided.
      const document = await api.uploadDocument(file)

      setDocs((previous) => [
        document,
        ...previous.filter(
          (item) => item.id !== document.id,
        ),
      ])

      // Automatically select the newly uploaded PDF.
      setSelectedDocumentIds((previous) => [
        ...new Set([...previous, document.id]),
      ])

      setInfo(
        `"${document.filename}" has been imported successfully.`,
      )

    } catch (err) {
      setError(errorMessage(err))

    } finally {
      setUploading(false)
    }
  }


  // ---------- File input ----------

  const onFile = (
    event: ChangeEvent<HTMLInputElement>,
  ) => {
    const file = event.target.files?.[0]

    // Allow the same file to be selected again.
    event.target.value = ''

    if (file) {
      void uploadPDF(file)
    }
  }


  // ---------- Drag and drop ----------

  const onDrop = (
    event: DragEvent<HTMLDivElement>,
  ) => {
    event.preventDefault()
    setDragging(false)

    if (busy) return

    if (event.dataTransfer.files.length > 1) {
      setError('Please import one PDF at a time.')
      return
    }

    const file = event.dataTransfer.files[0]

    if (file) {
      void uploadPDF(file)
    }
  }


  // ---------- Select PDF ----------

  const toggleDocument = (id: number) => {
    if (busy) return

    setSelectedDocumentIds((previous) =>
      previous.includes(id)
        ? previous.filter((item) => item !== id)
        : [...previous, id],
    )
  }


  // ---------- Remove PDF ----------

  const removeDocument = async (document: DocumentOut) => {
    if (busy) return

    const confirmed = window.confirm(
      `Remove "${document.filename}" from the Quiz Room?`,
    )

    if (!confirmed) return

    setRemovingDocument(document.id)
    setError('')
    setInfo('')

    try {
      await api.deleteDocument(document.id)

      setDocs((previous) =>
        previous.filter(
          (item) => item.id !== document.id,
        ),
      )

      setSelectedDocumentIds((previous) =>
        previous.filter(
          (id) => id !== document.id,
        ),
      )

      setInfo('PDF removed successfully.')

    } catch (err) {
      setError(errorMessage(err))

    } finally {
      setRemovingDocument(null)
    }
  }


  // ---------- Open saved quiz ----------

  const openQuiz = (item: SavedItem) => {
    if (busy) return

    const parsed = parseQuiz(item.content)

    if (!parsed) {
      setError(
        'This quiz has an invalid format and cannot be opened.',
      )
      return
    }

    setError('')
    setInfo('')
    setSelectedQuiz(item)
    setQuizData(parsed)
  }


  // ---------- Generate independent quiz ----------

  const generateQuiz = async () => {
    if (busy) return

    if (selectedDocumentIds.length === 0) {
      setError(
        'Import and select at least one PDF before generating a quiz.',
      )
      return
    }

    if (!validQuestionCount) {
      setError(
        `Please enter between ${MIN_QUESTIONS} and ` +
        `${MAX_QUESTIONS} questions.`,
      )
      return
    }

    setGenerating(true)
    setError('')
    setInfo('')

    try {
      // Generate exclusively from selected standalone PDFs.
      const generated = await api.generateQuiz(
        questionCount,
        {
          documentIds: [...selectedDocumentIds],
          standalone: true,
          fromTasks: false,
        },
      )

      const validated = parseQuiz(
        JSON.stringify(generated),
      )

      if (
        !validated ||
        validated.questions.length !== questionCount ||
        !validated.questions.every(
          (question) =>
            question.options.length === 4 &&
            typeof question.explanation === 'string' &&
            question.explanation.trim().length > 0,
        )
      ) {
        throw new Error(
          'The generated quiz is incomplete or invalid. Please try again.',
        )
      }

      // Save the generated quiz to the shared Library.
      const savedItem = await api.saveItem(
        'quiz',
        validated.title.slice(0, 200),
        JSON.stringify(validated),
      )

      // Update the saved quizzes list.
      setQuizzes((previous) => [
        savedItem,
        ...previous.filter(
          (item) => item.id !== savedItem.id,
        ),
      ])

      // Open the interactive quiz immediately.
      setSelectedQuiz(savedItem)
      setQuizData(validated)

      setInfo(
        'Your quiz has been generated and saved to the Library.',
      )

    } catch (err) {
      setError(errorMessage(err))

    } finally {
      setGenerating(false)
    }
  }


  // ---------- Close active quiz ----------

  const closeQuiz = () => {
    setSelectedQuiz(null)
    setQuizData(null)
    setError('')
    setInfo('')
  }


  // ---------- Delete saved quiz ----------

  const deleteQuiz = async (id: number) => {
    if (busy) return

    const confirmed = window.confirm(
      'Delete this quiz permanently?',
    )

    if (!confirmed) return

    setDeletingQuiz(id)
    setError('')
    setInfo('')

    try {
      await api.deleteItem(id)

      if (selectedQuiz?.id === id) {
        closeQuiz()
      }

      setQuizzes((previous) =>
        previous.filter((item) => item.id !== id),
      )

      setInfo('Quiz deleted successfully.')

    } catch (err) {
      setError(errorMessage(err))

    } finally {
      setDeletingQuiz(null)
    }
  }


  // ---------- Loading screen ----------

  if (loading) {
    return (
      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-8 sm:px-6">
        <div className="card p-8 text-center">
          <span className="spinner" />
          {' '}Loading your quizzes and documents...
        </div>
      </main>
    )
  }


  return (
    <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-8 sm:px-6">

      {/* ---------- Page heading ---------- */}

      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">

        <div>
          <h1 className="text-2xl font-bold">
            My quizzes
          </h1>

          <p className="mt-1 text-sm opacity-60">
            Generate quizzes from your PDFs, test your
            knowledge, and review your progress.
          </p>
        </div>

        <button
          type="button"
          className="btn btn-ghost btn-sm"
          onClick={() => void loadData()}
          disabled={busy || selectedQuiz !== null}
        >
          Refresh
        </button>

      </div>


      {/* ---------- Alerts ---------- */}

      {error && (
        <div
          className="alert alert-error mb-5"
          role="alert"
        >
          {error}
        </div>
      )}

      {info && (
        <div
          className="alert alert-success mb-5"
          role="status"
        >
          {info}
        </div>
      )}


      {/* ---------- Quiz generator ---------- */}

      {!selectedQuiz && (
        <section className="card stack gap-5 mb-6 p-5 sm:p-6">

          <div>
            <h2 className="text-lg font-bold">
              🧠 Create a new quiz
            </h2>

            <p className="mt-1 text-sm opacity-60">
              Import and select the PDFs you want
              to be quizzed on.
            </p>
          </div>


          {/* Hidden PDF input */}

          <input
            ref={fileRef}
            type="file"
            accept=".pdf,application/pdf"
            className="hidden"
            onChange={onFile}
            disabled={busy}
            tabIndex={-1}
            aria-hidden="true"
          />


          {/* PDF drop zone */}

          <div
            className="flex flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed p-6 text-center"
            style={{
              borderColor: dragging
                ? 'var(--color-primary)'
                : 'var(--color-border)',
              backgroundColor: dragging
                ? 'var(--color-muted)'
                : undefined,
            }}
            onDragOver={(event) => {
              event.preventDefault()

              if (!busy) {
                setDragging(true)
              }
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
          >

            <span className="text-4xl">
              📄
            </span>

            <h3 className="font-semibold">
              Import your course PDF
            </h3>

            <p className="text-sm opacity-60">
              Drag and drop a PDF here, or use the
              import button below.
            </p>

            <button
              type="button"
              className="btn btn-outline"
              disabled={
                busy || docs.length >= MAX_DOCUMENTS
              }
              onClick={() => fileRef.current?.click()}
            >
              {uploading ? (
                <>
                  <span className="spinner" />
                  Importing PDF...
                </>
              ) : (
                <>＋ Import PDF</>
              )}
            </button>

            <span className="text-xs opacity-60">
              PDF only · Maximum 10 MB per file
            </span>

            <span className="text-xs opacity-60">
              {docs.length}/{MAX_DOCUMENTS} documents imported
            </span>

          </div>


          {/* ---------- Imported PDFs ---------- */}

          {docs.length > 0 && (
            <div className="stack gap-3">

              <div className="flex flex-wrap items-center justify-between gap-2">

                <h3 className="font-semibold">
                  Imported documents
                </h3>

                <span className="badge badge-primary">
                  {selectedDocumentIds.length} selected
                </span>

              </div>

              {docs.map((document) => {
                const selected =
                  selectedDocumentIds.includes(document.id)

                return (
                  <div
                    key={document.id}
                    className="flex items-center gap-3 rounded-lg border p-3"
                    style={{
                      borderColor: selected
                        ? 'var(--color-primary)'
                        : 'var(--color-border)',
                    }}
                  >

                    <input
                      type="checkbox"
                      checked={selected}
                      disabled={busy}
                      onChange={() =>
                        toggleDocument(document.id)
                      }
                      aria-label={`Select ${document.filename}`}
                      className="h-4 w-4 shrink-0 cursor-pointer"
                    />

                    <span className="text-2xl">
                      📄
                    </span>

                    <div className="min-w-0 flex-1">

                      <p
                        className="truncate text-sm font-semibold"
                        title={document.filename}
                      >
                        {document.filename}
                      </p>

                      <p className="mt-1 text-xs opacity-60">
                        {selected
                          ? 'Selected for quiz generation'
                          : 'Not selected'}
                      </p>

                    </div>

                    <button
                      type="button"
                      className="btn btn-ghost btn-sm shrink-0"
                      disabled={busy}
                      aria-label={`Remove ${document.filename}`}
                      title="Remove PDF"
                      onClick={() =>
                        void removeDocument(document)
                      }
                    >
                      {removingDocument === document.id
                        ? <span className="spinner" />
                        : '✕'}
                    </button>

                  </div>
                )
              })}

              <div className="flex flex-wrap gap-2">

                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  disabled={busy}
                  onClick={() =>
                    setSelectedDocumentIds(
                      docs.map((document) => document.id),
                    )
                  }
                >
                  Select all
                </button>

                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  disabled={busy}
                  onClick={() =>
                    setSelectedDocumentIds([])
                  }
                >
                  Clear selection
                </button>

              </div>

            </div>
          )}


          {/* ---------- Quiz configuration ---------- */}

          <div
            className="flex flex-wrap items-center justify-between gap-4 border-t pt-4"
            style={{
              borderColor: 'var(--color-border)',
            }}
          >

            <div>
              <label
                htmlFor="quiz-question-count"
                className="font-semibold"
              >
                Number of questions
              </label>

              <p className="mt-1 text-xs opacity-60">
                Minimum {MIN_QUESTIONS} · Maximum {MAX_QUESTIONS}
              </p>
            </div>

            <input
              id="quiz-question-count"
              type="number"
              min={MIN_QUESTIONS}
              max={MAX_QUESTIONS}
              step={1}
              className="input w-24 text-center"
              value={questionCount || ''}
              disabled={busy}
              onChange={(event) =>
                setQuestionCount(
                  Number(event.target.value),
                )
              }
            />

          </div>


          {/* ---------- Generate button ---------- */}

          <button
            type="button"
            className="btn btn-gradient w-full"
            onClick={() => void generateQuiz()}
            disabled={
              busy ||
              selectedDocumentIds.length === 0 ||
              !validQuestionCount
            }
          >
            {generating ? (
              <>
                <span className="spinner" />
                Generating quiz...
              </>
            ) : (
              <>✨ Generate quiz</>
            )}
          </button>

          {generating ? (
            <p
              className="text-center text-xs opacity-60"
              role="status"
            >
              Creating questions and explanations from
              your selected PDFs. Larger quizzes may
              take several minutes.
            </p>
          ) : selectedDocumentIds.length === 0 ? (
            <p className="text-center text-xs opacity-60">
              Select at least one PDF to enable quiz generation.
            </p>
          ) : (
            <p className="text-center text-xs opacity-60">
              Questions will be generated exclusively
              from your selected documents.
            </p>
          )}

        </section>
      )}


      {/* ---------- Saved quizzes ---------- */}

      {!selectedQuiz || !quizData ? (

        quizzes.length === 0 ? (

          <div className="card p-8 text-center">

            <div className="mb-3 text-4xl">
              📝
            </div>

            <h2 className="text-lg font-semibold">
              No saved quizzes yet
            </h2>

            <p className="mt-2 text-sm opacity-60">
              Import a PDF and generate your first quiz.
              Your saved quizzes will appear here.
            </p>

          </div>

        ) : (

          <section>

            <div className="mb-4 flex items-center justify-between">

              <h2 className="text-lg font-semibold">
                Your saved quizzes
              </h2>

              <span className="badge">
                {quizzes.length}{' '}
                quiz{quizzes.length === 1 ? '' : 'zes'}
              </span>

            </div>

            <div className="grid gap-4 sm:grid-cols-2">

              {quizzes.map((quiz) => {
                const parsed = parseQuiz(quiz.content)

                return (
                  <article
                    className="card p-5"
                    key={quiz.id}
                  >

                    <div className="mb-3 flex items-start justify-between gap-3">

                      <div className="min-w-0">

                        <h3 className="truncate font-semibold">
                          {parsed?.title || quiz.title}
                        </h3>

                        <p className="mt-1 text-xs opacity-60">
                          Saved on{' '}
                          {new Date(
                            quiz.created_at,
                          ).toLocaleDateString()}
                        </p>

                      </div>

                      <span className="text-2xl">
                        🧠
                      </span>

                    </div>

                    <p className="mb-4 text-sm opacity-70">
                      {parsed
                        ? `${parsed.questions.length} questions`
                        : 'Quiz format not recognized'}
                    </p>

                    <div className="flex gap-2">

                      <button
                        type="button"
                        className="btn btn-primary btn-sm flex-1"
                        disabled={!parsed || busy}
                        onClick={() => openQuiz(quiz)}
                      >
                        Start quiz
                      </button>

                      <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        disabled={busy}
                        onClick={() =>
                          void deleteQuiz(quiz.id)
                        }
                        aria-label={`Delete ${quiz.title}`}
                      >
                        {deletingQuiz === quiz.id
                          ? 'Deleting...'
                          : 'Delete'}
                      </button>

                    </div>

                  </article>
                )
              })}

            </div>

          </section>

        )

      ) : (

        /* ---------- Interactive quiz ---------- */

        <section className="card stack min-w-0 p-6">

          <div
            className="row justify-between border-b pb-3"
            style={{
              borderColor: 'var(--color-border)',
            }}
          >

            <div className="stack gap-1 min-w-0">

              <span className="badge badge-primary w-fit">
                Quiz
              </span>

              <h3 className="text-lg font-bold">
                {quizData.title}
              </h3>

              <span
                className="text-xs"
                style={{
                  color: 'var(--color-muted-foreground)',
                }}
              >
                {new Date(
                  selectedQuiz.created_at,
                ).toLocaleString()}
              </span>

            </div>

            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={closeQuiz}
            >
              ← Back to quizzes
            </button>

          </div>

          {/* Same interactive component as Library */}

          <div className="min-w-0 pt-4">

            <QuizPlayer
              key={selectedQuiz.id}
              questions={quizData.questions}
            />

          </div>

        </section>

      )}

    </main>
  )
}
