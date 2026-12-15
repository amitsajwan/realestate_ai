"""
User Model for FastAPI Users 13.0.0
===================================
Following the official FastAPI Users documentation
"""

from typing import Optional, List
from datetime import datetime
from beanie import Document, PydanticObjectId
from fastapi_users import schemas
from pydantic import EmailStr, Field


class User(Document):
    """User model for Beanie ODM compatible with FastAPI Users 14.0.1"""
    
    # Required fields from BaseUser
    email: EmailStr
    hashed_password: str
    is_active: bool = True
    is_superuser: bool = False
    is_verified: bool = False
    
    # id field inherited from Document (alias for _id)
    
    # Additional fields for real estate platform
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    company: Optional[str] = None
    
    # Professional details from onboarding
    position: Optional[str] = None
    license_number: Optional[str] = None
    business_type: Optional[str] = None
    target_audience: Optional[str] = None
    
    # AI preferences from onboarding
    ai_style: Optional[str] = None
    ai_tone: Optional[str] = None
    
    # Branding information from onboarding
    brand_style: Optional[str] = None
    brand_personality: Optional[str] = None
    brand_keywords: Optional[str] = None
    brand_inspiration: Optional[str] = None
    
    # Social media and preferences
    facebook_page: Optional[str] = None
    preferences: Optional[List[str]] = []
    profile_photo: Optional[str] = None
    
    # Studio role (app.modules.onboarding.roles): admin | presales | sales | agent; None = admin for the owner, agent otherwise
    studio_role: Optional[str] = None

    # Onboarding fields
    onboarding_completed: bool = False
    onboarding_step: int = 0
    
    # Alias for frontend compatibility
    # Temporarily disabled to fix serialization issue
    # @property
    # def onboardingCompleted(self) -> bool:
    #     return self.onboarding_completed
    
    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    class Settings:
        name = "users"
        email_collation = {"locale": "en", "strength": 2}


class UserCreate(schemas.BaseUserCreate):
    """User creation model"""
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    company: Optional[str] = None


class UserUpdate(schemas.BaseUserUpdate):
    """User update model"""
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    company: Optional[str] = None
    onboarding_completed: Optional[bool] = None
    onboarding_step: Optional[int] = None


class UserRead(schemas.BaseUser[str]):
    """User read model"""
    id: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    company: Optional[str] = None
    onboarding_completed: bool = False
    onboarding_step: int = 0
    created_at: datetime
    updated_at: datetime
    
    # No aliases needed - using camelCase directly
    
    @classmethod
    def model_validate(cls, obj, **kwargs):
        """Override to handle ObjectId conversion to string"""
        try:
            # Handle both object and dictionary inputs
            if isinstance(obj, dict):
                # If it's already a dict, convert id if it's an ObjectId
                if 'id' in obj and hasattr(obj['id'], '__str__') and not isinstance(obj['id'], str):
                    obj = obj.copy()
                    obj['id'] = str(obj['id'])
                # Handle MongoDB _id to id mapping
                if '_id' in obj and 'id' not in obj:
                    obj = obj.copy()
                    obj['id'] = str(obj['_id'])
                    if '_id' in obj:
                        del obj['_id']
            elif hasattr(obj, 'id'):
                # Convert ObjectId to string
                if hasattr(obj, 'model_dump'):
                    obj_dict = obj.model_dump()
                else:
                    obj_dict = obj.__dict__.copy()
                obj_dict['id'] = str(obj.id)
                obj = obj_dict
            elif hasattr(obj, '_id'):
                # Handle MongoDB _id field
                if hasattr(obj, 'model_dump'):
                    obj_dict = obj.model_dump()
                else:
                    obj_dict = obj.__dict__.copy()
                obj_dict['id'] = str(obj._id)
                if '_id' in obj_dict:
                    del obj_dict['_id']
                obj = obj_dict
            
            return super().model_validate(obj, **kwargs)
        except Exception as e:
            # Fallback to default validation
            return super().model_validate(obj, **kwargs)
    
    @classmethod
    def from_orm(cls, obj):
        """Create UserRead from ORM object with proper ID conversion"""
        if hasattr(obj, 'model_dump'):
            data = obj.model_dump()
        else:
            data = obj.__dict__.copy()
        
        # Convert ObjectId to string
        if 'id' in data and hasattr(data['id'], '__str__') and not isinstance(data['id'], str):
            data['id'] = str(data['id'])
        elif '_id' in data and 'id' not in data:
            data['id'] = str(data['_id'])
            del data['_id']
        
        return cls(**data)