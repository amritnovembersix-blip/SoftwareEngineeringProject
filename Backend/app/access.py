"""Who may see what. Every data endpoint needs a logged-in user (app.auth.current_user):

- An **admin** sees every classroom and student.
- A **teacher** sees only the classrooms they teach (classroom.teacher_id) and the students
  enrolled in them. Anything else is 403.

Missing things are still 404 (checked first), so a teacher learns nothing new from a 403 about a
classroom ID they guessed: it exists, and that's all.
"""
from fastapi import HTTPException, status

from app import db
from app.auth import CurrentUser


def _forbidden(what: str) -> HTTPException:
    return HTTPException(status.HTTP_403_FORBIDDEN, f"this {what} is not in your classes")


_ENROLLED = "SELECT classroom_id FROM enrollment WHERE student_id = %s"


def classroom_filter(user: CurrentUser) -> tuple[str, tuple]:
    """A SQL condition on classroom alias `c` limiting rows to what the user may see."""
    if user.is_admin:
        return "true", ()
    if user.is_student:  # the classes they're enrolled in
        return f"c.id IN ({_ENROLLED})", (user.student_id,)
    return "c.teacher_id = %s", (user.teacher_id,)


def own_classrooms(user: CurrentUser, column: str) -> tuple[str, tuple]:
    """A SQL condition limiting `column` (a classroom id, e.g. `a.classroom_id`) to the user's classes.

    `require_student` lets a teacher in if the student is in any of their classes, but a student can
    also be in another teacher's class. Every query of a student's data adds this condition, so a
    shared student shows each teacher only their own class's work (FERPA). Admins see everything.
    """
    if user.is_admin:
        return "true", ()
    if user.is_student:
        return f"{column} IN ({_ENROLLED})", (user.student_id,)
    return f"{column} IN (SELECT id FROM classroom WHERE teacher_id = %s)", (user.teacher_id,)


def require_classroom(user: CurrentUser, classroom_id: str) -> None:
    """404 if the classroom doesn't exist, 403 if it isn't this teacher's."""
    rows = db.query("SELECT teacher_id FROM classroom WHERE id = %s", (classroom_id,))
    if not rows:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "classroom not found")
    if user.is_student:  # every class view shows other students
        raise _forbidden("classroom")
    if not user.is_admin and rows[0]["teacher_id"] != user.teacher_id:
        raise _forbidden("classroom")


def require_class_teacher(user: CurrentUser, classroom_id: str, action: str) -> None:
    """404/403 as require_classroom, then 403 unless the user is this class's own teacher.

    For actions only the teacher may take (comment on an AI summary, talk to the class analyst):
    an admin (principal) can look at a class, but not act for its teacher."""
    require_classroom(user, classroom_id)
    if user.is_admin or not user.teacher_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"only the class's teacher can {action}")


def require_student(user: CurrentUser, student_id: str) -> None:
    """404 if the student doesn't exist, 403 if they were never enrolled in this teacher's classes.

    Past enrollments count too, so a teacher can still see work from a student who has left."""
    if not db.query("SELECT 1 FROM student WHERE id = %s", (student_id,)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "student not found")
    if user.is_admin:
        return
    if user.is_student:  # only their own record
        if student_id != user.student_id:
            raise _forbidden("student")
        return
    if not db.query("""
            SELECT 1 FROM enrollment e JOIN classroom c ON c.id = e.classroom_id
            WHERE e.student_id = %s AND c.teacher_id = %s LIMIT 1""", (student_id, user.teacher_id)):
        raise _forbidden("student")
