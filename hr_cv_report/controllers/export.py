# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""JSON export of an employee's CV — for integration with external systems.

Why a controller and not a server action: an export is consumed by a
program, and a program wants a stable URL and a 403 when it lacks rights,
not an HTML page with an error dialog.

THE ACCESS RULE, which the spec calls out explicitly:

    an HR user (hr.group_hr_user) may export any employee's CV;
    everyone else may export only their own.

That second half is the one that matters. hr_skills grants every internal
user read on hr.resume.line and hr.employee.skill, so "can read the
records" is not the same as "may export this person's CV". The check is
therefore on the EMPLOYEE, not on the lines.
"""

import json

from odoo import http
from odoo.http import request


class HrCvExport(http.Controller):

    @http.route(['/hr/cv/export'], type='http', auth='user')
    def cv_export(self, employee_id=None, **kw):
        try:
            employee_id = int(employee_id or 0)
        except (TypeError, ValueError):
            employee_id = 0

        user = request.env.user
        is_hr = user.has_group('hr.group_hr_user')

        if employee_id:
            employee = request.env['hr.employee'].browse(employee_id).exists()
        else:
            employee = user.employee_id

        if not employee:
            return self._forbidden('Unknown employee.')
        if not is_hr and employee != user.employee_id:
            return self._forbidden(
                'You may only export your own CV.')

        payload = self._cv_payload(employee)
        return request.make_response(
            json.dumps(payload, indent=2, ensure_ascii=False,
                       default=str),
            headers=[
                ('Content-Type', 'application/json; charset=utf-8'),
                ('Content-Disposition',
                 'attachment; filename="cv-%s.json"' % employee.id),
            ])

    def _forbidden(self, message):
        return request.make_response(
            json.dumps({'error': message}),
            status=403,
            headers=[('Content-Type', 'application/json; charset=utf-8')])

    def _cv_payload(self, employee):
        """Every field of every line and skill.

        The spec asks for "all their fields", so the payload is built from
        the record's own field list rather than a hand-picked subset that
        drifts when a module adds a field.
        """
        return {
            'employee': {
                'id': employee.id,
                'name': employee.name,
                'job_title': employee.job_title or employee.job_id.name,
                'department': employee.department_id.name,
                'work_email': employee.work_email,
                'work_phone': employee.work_phone,
            },
            'resume_lines': [self._readable(line) for line
                             in employee.resume_line_ids],
            'skills': [self._readable(skill) for skill
                       in employee.employee_skill_ids],
            'resume_groups': [
                {'type': group['name'],
                 'lines': [self._readable(line)
                           for line in group['lines']]}
                for group in employee._get_cv_resume_groups()],
            'skill_groups': [
                {'type': group['name'],
                 'skills': [self._readable(skill)
                            for skill in group['skills']]}
                for group in employee._get_cv_skill_groups()],
        }

    def _readable(self, record):
        """A record as a dict of its stored, human-meaningful fields.

        Binary and technical fields are skipped: an export of a CV should
        not carry image blobs, and `create_uid` is not the employee's data.
        """
        skip = {'create_uid', 'write_uid', 'create_date', 'write_date',
                'display_name', '__last_update'}
        values = {}
        for name, field in record._fields.items():
            if name in skip:
                continue
            if field.type in ('binary', 'one2many', 'many2many'):
                continue
            if field.type == 'many2one':
                values[name] = record[name].display_name \
                    if record[name] else None
                continue
            values[name] = record[name]
        return values
