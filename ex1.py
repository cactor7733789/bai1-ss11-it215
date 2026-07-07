from fastapi import FastAPI, status, HTTPException, Depends, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import create_engine, Column, Integer, String, Boolean
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from sqlalchemy.exc import IntegrityError
from datetime import datetime, timezone
import pymysql
import os

DATABASE_URL = "mysql+pymysql://root:Chaobacon1234%40@localhost:3306/parking_db"

try:
    conn = pymysql.connect(host="localhost", port=3306, user="root", password="Chaobacon1234@")
    cursor = conn.cursor()
    cursor.execute("CREATE DATABASE IF NOT EXISTS parking_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
    conn.close()
except Exception as e:
    print(f"Lưu ý: Không thể tự động tạo database 'parking_db': {e}")

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class ParkingSlot(Base):
    __tablename__ = "parking_slots"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    slot_code = Column(String(50), unique=True, nullable=False)
    zone_name = Column(String(255), nullable=False)
    max_weight = Column(Integer, nullable=False)
    is_available = Column(Boolean, default=True, nullable=False)

try:
    Base.metadata.create_all(bind=engine)
except Exception as e:
    print(f"Lưu ý: Không thể tạo các bảng trong database: {e}")
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class ParkingSlotCreate(BaseModel):
    slot_code: str = Field(..., min_length=1)
    zone_name: str = Field(..., min_length=3)
    max_weight: int = Field(..., gt=0)
    is_available: bool = True

    @field_validator('zone_name')
    @classmethod
    def validate_zone_name(cls, v: str) -> str:
        stripped = v.strip()
        if len(stripped) < 3:
            raise ValueError("Tên khu vực không được rỗng và phải có độ dài tối thiểu là 3 ký tự")
        return stripped

    @field_validator('slot_code')
    @classmethod
    def validate_slot_code(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Mã vị trí đỗ xe không được rỗng")
        return stripped

def standard_response(status_code: int, message: str, data=None, error=None, path: str = ""):
    return {
        "statusCode": status_code,
        "message": message,
        "error": error,
        "data": data,
        "path": path,
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    }

def slot_to_dict(slot: ParkingSlot):
    return {
        "id": slot.id,
        "slot_code": slot.slot_code,
        "zone_name": slot.zone_name,
        "max_weight": slot.max_weight,
        "is_available": bool(slot.is_available)
    }

app = FastAPI(
    title="API Quản lý Vị trí Xe Công nghệ tại Bãi đỗ",
    description="Hệ thống quản lý thông tin các vị trí đỗ xe tại bãi trung chuyển trung tâm"
)

@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    error_names = {
        400: "Bad Request",
        401: "Unauthorized",
        403: "Forbidden",
        404: "Not Found",
        405: "Method Not Allowed",
        409: "Conflict",
        422: "Unprocessable Entity",
        500: "Internal Server Error"
    }
    err_name = error_names.get(exc.status_code, "Error")
    return JSONResponse(
        status_code=exc.status_code,
        content=standard_response(
            status_code=exc.status_code,
            message=exc.detail,
            error=err_name,
            data=None,
            path=request.url.path
        )
    )

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    error_messages = []
    for err in errors:
        loc = " -> ".join([str(x) for x in err.get("loc", []) if x != "body"])
        msg = err.get("msg", "Giá trị không hợp lệ")
        error_messages.append(f"{loc}: {msg}" if loc else msg)
    
    combined_message = "; ".join(error_messages)
    
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content=standard_response(
            status_code=status.HTTP_400_BAD_REQUEST,
            message=f"Dữ liệu không hợp lệ: {combined_message}",
            error="Bad Request",
            data=None,
            path=request.url.path
        )
    )

@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=standard_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            message=f"Hệ thống xảy ra sự cố nghẽn mạch: {str(exc)}",
            error="Internal Server Error",
            data=None,
            path=request.url.path
        )
    )

@app.post("/parking-slots", status_code=status.HTTP_201_CREATED)
def create_parking_slot(payload: ParkingSlotCreate, request: Request, db: Session = Depends(get_db)):
    # Check duplicate slot_code before insertion
    existing = db.query(ParkingSlot).filter(ParkingSlot.slot_code == payload.slot_code).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Slot code already exists"
        )
        
    new_slot = ParkingSlot(
        slot_code=payload.slot_code,
        zone_name=payload.zone_name,
        max_weight=payload.max_weight,
        is_available=payload.is_available
    )
    
    try:
        db.add(new_slot)
        db.commit()
        db.refresh(new_slot)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Slot code already exists"
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Lỗi cơ sở dữ liệu: {str(e)}"
        )
        
    return standard_response(
        status_code=status.HTTP_201_CREATED,
        message="Thêm vị trí đỗ xe thành công",
        data=slot_to_dict(new_slot),
        path=request.url.path
    )

@app.get("/parking-slots", status_code=status.HTTP_200_OK)
def get_parking_slots(request: Request, db: Session = Depends(get_db)):
    slots = db.query(ParkingSlot).all()
    data_list = [slot_to_dict(slot) for slot in slots]
    return standard_response(
        status_code=status.HTTP_200_OK,
        message="Lấy danh sách thành công",
        data=data_list,
        path=request.url.path
    )

@app.get("/parking-slots/{slot_id}", status_code=status.HTTP_200_OK)
def get_parking_slot_detail(slot_id: int, request: Request, db: Session = Depends(get_db)):
    slot = db.query(ParkingSlot).filter(ParkingSlot.id == slot_id).first()
    if not slot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Parking slot not found"
        )
    return standard_response(
        status_code=status.HTTP_200_OK,
        message="Lấy chi tiết vị trí đỗ xe thành công",
        data=slot_to_dict(slot),
        path=request.url.path
    )
