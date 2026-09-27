import asyncio
import os
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import AsyncSessionLocal
from app.services import auth_service
from app.models import Problem, User
from app.schemas.user import UserCreate

CATEGORIES = [
    "healthcare",
    "education",
    "fintech",
    "b2b services",
    "technology",
    "design",
    "science",
    "marketing",
    "lifestyle"
]

USERS_DATA = [
    {
        "name": "Alice Wonderland",
        "email": "alice@example.com",
        "password": "password123",
        "poster_type": "individual",
        "avatar_url": "https://images.unsplash.com/photo-1494790108377-be9c29b29330?auto=format&fit=crop&w=150&q=80",
        "bio": "I am a passionate developer and designer.",
    },
    {
        "name": "Bob Builder",
        "email": "bob@example.com",
        "password": "password123",
        "poster_type": "individual",
        "avatar_url": "https://images.unsplash.com/photo-1599566150163-29194dcaad36?auto=format&fit=crop&w=150&q=80",
        "bio": "Building the future one block at a time.",
    },
    {
        "name": "Charlie Chaplin",
        "email": "charlie@example.com",
        "password": "password123",
        "poster_type": "individual",
        "avatar_url": "https://images.unsplash.com/photo-1527980965255-d3b416303d12?auto=format&fit=crop&w=150&q=80",
        "bio": "Comedy and coding are my passions.",
    },
]

async def seed():
    async with AsyncSessionLocal() as db:
        users = []
        for u_data in USERS_DATA:
            # Check if user exists
            from sqlalchemy.future import select
            result = await db.execute(select(User).where(User.email == u_data["email"]))
            user = result.scalars().first()
            if not user:
                user_create = UserCreate(
                    email=u_data["email"],
                    password=u_data["password"],
                    name=u_data["name"],
                    poster_type=u_data["poster_type"]
                )
                user = await auth_service.create_user_direct(db, user_create)
                user.avatar_url = u_data["avatar_url"]
                user.bio = u_data["bio"]
                await db.commit()
            users.append(user)

        # Optionally clear existing problems to avoid duplicates when re-seeding
        from sqlalchemy import text
        await db.execute(text("TRUNCATE problems CASCADE"))
        
        COVER_IMAGES = [
            "https://images.unsplash.com/photo-1518770660439-4636190af475?auto=format&fit=crop&w=800&q=80", # Tech chip
            "https://images.unsplash.com/photo-1498050108023-c5249f4df085?auto=format&fit=crop&w=800&q=80", # Coding
            "https://images.unsplash.com/photo-1504384308090-c894fdcc538d?auto=format&fit=crop&w=800&q=80", # Office desk
            "https://images.unsplash.com/photo-1551288049-bebda4e38f71?auto=format&fit=crop&w=800&q=80", # Data visualization
            "https://images.unsplash.com/photo-1573164713988-8665fc963095?auto=format&fit=crop&w=800&q=80", # People collaborating
            "https://images.unsplash.com/photo-1507679799987-c73779587ccf?auto=format&fit=crop&w=800&q=80", # Business team
            "https://images.unsplash.com/photo-1531482615713-2afd69097998?auto=format&fit=crop&w=800&q=80", # Meeting
            "https://images.unsplash.com/photo-1454165804606-c3d57bc86b40?auto=format&fit=crop&w=800&q=80", # Consultation
            "https://images.unsplash.com/photo-1460925895917-afdab827c52f?auto=format&fit=crop&w=800&q=80", # Analytics
            "https://images.unsplash.com/photo-1522071820081-009f0129c71c?auto=format&fit=crop&w=800&q=80", # Students/Team
            "https://images.unsplash.com/photo-1519389950473-47ba0277781c?auto=format&fit=crop&w=800&q=80", # Desk workspace
            "https://images.unsplash.com/photo-1530893609608-31a920943958?auto=format&fit=crop&w=800&q=80", # Science/Tech
        ]

        # Create problems
        problem_count = 0
        for category_idx, category in enumerate(CATEGORIES):
            for i in range(4):
                user = users[i % len(users)]
                title = f"Innovative {category.capitalize()} Project {i+1}"
                description = f"This is an amazing project in the {category} space. We are looking for talented individuals to collaborate."
                details = f"Detailed description for {title}. This project aims to revolutionize the way we think about {category}. It involves deep tech and high impact."
                
                # Cycle through the beautiful Unsplash images
                image_url = COVER_IMAGES[problem_count % len(COVER_IMAGES)]
                
                problem = Problem(
                    title=title,
                    description=description,
                    details=details,
                    category=category,
                    project_type="collaboration" if i % 2 == 0 else "freelance",
                    timeline="3 months",
                    image_url=image_url,
                    user_id=user.id
                )
                db.add(problem)
                problem_count += 1
        
        await db.commit()
        print(f"Seed complete. Added {len(users)} users and {problem_count} problems.")

if __name__ == "__main__":
    asyncio.run(seed())
