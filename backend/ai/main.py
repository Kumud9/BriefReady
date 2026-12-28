from contextlib import asynccontextmanager
import traceback

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, model_validator

from ai.brief import generate_project_brief
from ai.clarifications import (
    default_session_store,
    regenerate_updated_brief,
    submit_clarification_answer,
)
from ai.evidence import verify_evidence
from ai.extraction import extract_requirements
from ai.schemas import ProjectAnalysis


@asynccontextmanager
async def lifespan(_: FastAPI):
    default_session_store.load_all_sessions()
    yield


app = FastAPI(
    title="BriefReady AI Service",
    description="AI-powered project requirement analysis",
    version="0.1.0",
    lifespan=lifespan,
)


class AnalysisRequest(BaseModel):
    project_request: str = Field(min_length=5, max_length=15000)


class GenerateBriefRequest(BaseModel):
    project_request: str | None = Field(
        default=None, min_length=5, max_length=15000
    )
    analysis: ProjectAnalysis | None = None

    @model_validator(mode="after")
    def validate_inputs(self):
        if self.analysis is None and (
            self.project_request is None or not self.project_request.strip()
        ):
            raise ValueError(
                "Either 'project_request' or 'analysis' must be provided."
            )
        return self


class ClarificationAnswerRequest(BaseModel):
    session_id: str = Field(min_length=1)
    question_id: str = Field(min_length=1)
    answer: str


class UpdateBriefRequest(BaseModel):
    session_id: str = Field(min_length=1)


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "BriefReady AI",
    }


@app.post("/analyze")
def analyze_project(request: AnalysisRequest):
    try:
        result = extract_requirements(request.project_request)
        return result.model_dump()

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )

    except Exception as error:
        print("\n========== BRIEFREADY AI ERROR ==========")
        traceback.print_exc()
        print("=========================================\n")

        raise HTTPException(
            status_code=502,
            detail=f"AI processing failed: {str(error)}",
        )


@app.post("/generate-brief")
def generate_brief(request: GenerateBriefRequest):
    try:
        if request.analysis is not None:
            if request.project_request is not None:
                if not request.project_request.strip():
                    raise ValueError("Project request cannot be empty.")
                analysis = verify_evidence(
                    request.project_request, request.analysis
                )
            else:
                analysis = request.analysis
            brief = generate_project_brief(analysis)
        else:
            analysis = extract_requirements(request.project_request or "")
            brief = generate_project_brief(analysis)

        session = default_session_store.create_session(
            analysis=analysis,
            brief=brief,
            original_request=request.project_request,
        )
        return session.current_brief.model_dump()

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )

    except Exception as error:
        print("\n========== BRIEFREADY AI ERROR ==========")
        traceback.print_exc()
        print("=========================================\n")

        raise HTTPException(
            status_code=502,
            detail=f"Brief generation failed: {str(error)}",
        )


@app.post("/clarifications/answer")
def answer_clarification(request: ClarificationAnswerRequest):
    try:
        result = submit_clarification_answer(
            question_id=request.question_id,
            answer=request.answer,
            session_id=request.session_id,
        )
        return result.model_dump()

    except KeyError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )

    except Exception as error:
        print("\n========== BRIEFREADY AI ERROR ==========")
        traceback.print_exc()
        print("=========================================\n")

        raise HTTPException(
            status_code=502,
            detail=f"Clarification processing failed: {str(error)}",
        )


@app.post("/generate-brief/updated")
def generate_updated_brief(request: UpdateBriefRequest):
    try:
        brief = regenerate_updated_brief(session_id=request.session_id)
        return brief.model_dump()

    except KeyError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )

    except Exception as error:
        print("\n========== BRIEFREADY AI ERROR ==========")
        traceback.print_exc()
        print("=========================================\n")

        raise HTTPException(
            status_code=502,
            detail=f"Updated brief generation failed: {str(error)}",
        )
