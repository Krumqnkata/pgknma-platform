"""What goes with a deleted record.

Before deleting, Django asks for the right to delete everything that hangs on the record. Some of it nobody may delete
by hand, for example who has read a notification or the points of a person, and because of it the record itself could
not be deleted by anybody. `goes_with` names these parts: they have no life of their own and go with the record.

test_admin_delete.py finds a kind that hangs on another one and is forgotten here.
"""


class GoesWithMixin:
    goes_with = ()

    def get_deleted_objects(self, objs, request):
        to_delete, model_count, perms_needed, protected = super().get_deleted_objects(objs, request)
        return to_delete, model_count, perms_needed - {model._meta.verbose_name for model in self.goes_with}, protected
