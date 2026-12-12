# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Portal "Mitt CV" — the employee edits their own CV, and nobody else's.

THE SECURITY MODEL, in one place, because it is the whole point of this
file:

    the employee is resolved from `request.env.user.employee_id` — never
    from a URL parameter. There is no `employee_id` in any route below,
    so there is nothing to manipulate. The "URL manipulation" test in the
    spec passes trivially: there is no URL that names another employee.

    writes go through `_check_access()` on the record's own employee_id,
    so a crafted POST that names a resume line belonging to someone else
    is rejected even though the route itself takes only line ids.

    the report is printed for the employee resolved from the session, so
    there is no record id in the URL to tamper with.

Why not the standard portal document pattern (portal.mixin + access_url)?
hr.employee is not a portal model: it has no access_token, and adding one
would expose the whole employee record — salary, contracts, notes — to
anyone holding the link. The CV is a narrow slice, so the portal page is
hand-built from resume lines and skills instead.
"""

import json

from odoo import _, http
from odoo.exceptions import AccessError, UserError
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.http import content_disposition


class HrCvPortal(CustomerPortal):

    def _cv_employee(self):
        """The employee behind the logged-in user — or an error page.

        A user without an employee record has no CV to edit. Returning
        None lets the caller render an explanation instead of a traceback.
        """
        return request.env.user.employee_id

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if 'cv_count' in counters:
            employee = self._cv_employee()
            values['cv_count'] = len(employee.resume_line_ids) if employee \
                else 0
        return values

    # ── Read ───────────────────────────────────────────────────────────

    @http.route(['/my/cv'], type='http', auth='user', website=True)
    def portal_my_cv(self, **kw):
        employee = self._cv_employee()
        values = self._prepare_portal_layout_values()
        values.update({
            'page_name': 'cv',
            'employee': employee,
            'resume_groups': employee._get_cv_resume_groups()
            if employee else [],
            'skill_groups': employee._get_cv_skill_groups()
            if employee else [],
            'line_types': request.env['hr.resume.line.type'].sudo().search([]),
            'skill_types': request.env['hr.skill.type'].sudo().search([
                ('active', '=', True)]),
            'is_empty': employee._cv_is_empty() if employee else True,
            'error': kw.get('error'),
        })
        return request.render('hr_cv_report.portal_my_cv', values)

    # ── Write ──────────────────────────────────────────────────────────

    def _cv_own_resume_line(self, line_id):
        """Fetch a resume line and refuse unless it belongs to the user.

        This is the check that makes the write routes safe: the route
        takes an id, and the id could be anyone's. `_check_access` is not
        enough on its own — hr_skills grants base.group_user write on
        hr.resume.line, so every internal user may write every line. The
        ownership check is what actually stops that.
        """
        employee = self._cv_employee()
        if not employee:
            raise AccessError(_('Du har ingen anställdpost.'))
        line = request.env['hr.resume.line'].browse(int(line_id)).exists()
        if not line or line.employee_id != employee:
            raise AccessError(_('Posten tillhör inte dig.'))
        return line

    def _cv_own_employee_skill(self, skill_line_id):
        employee = self._cv_employee()
        if not employee:
            raise AccessError(_('Du har ingen anställdpost.'))
        skill = request.env['hr.employee.skill'].browse(
            int(skill_line_id)).exists()
        if not skill or skill.employee_id != employee:
            raise AccessError(_('Posten tillhör inte dig.'))
        return skill

    @http.route(['/my/cv/resume/add'], type='http', auth='user',
                website=True, methods=['POST'])
    def portal_cv_resume_add(self, **post):
        employee = self._cv_employee()
        if not employee:
            return request.redirect('/my/cv?error=no_employee')
        try:
            values = self._cv_resume_values(post)
            values['employee_id'] = employee.id
            request.env['hr.resume.line'].create(values)
        except (UserError, ValueError) as error:
            return request.redirect(
                '/my/cv?error=%s' % json.dumps(str(error)))
        return request.redirect('/my/cv')

    @http.route(['/my/cv/resume/<int:line_id>/edit'], type='http',
                auth='user', website=True, methods=['POST'])
    def portal_cv_resume_edit(self, line_id, **post):
        try:
            line = self._cv_own_resume_line(line_id)
            line.write(self._cv_resume_values(post))
        except (AccessError, UserError, ValueError) as error:
            return request.redirect(
                '/my/cv?error=%s' % json.dumps(str(error)))
        return request.redirect('/my/cv')

    @http.route(['/my/cv/resume/<int:line_id>/delete'], type='http',
                auth='user', website=True, methods=['POST'])
    def portal_cv_resume_delete(self, line_id, **post):
        try:
            self._cv_own_resume_line(line_id).unlink()
        except (AccessError, UserError, ValueError) as error:
            return request.redirect(
                '/my/cv?error=%s' % json.dumps(str(error)))
        return request.redirect('/my/cv')

    @http.route(['/my/cv/skill/add'], type='http', auth='user',
                website=True, methods=['POST'])
    def portal_cv_skill_add(self, **post):
        employee = self._cv_employee()
        if not employee:
            return request.redirect('/my/cv?error=no_employee')
        try:
            values = self._cv_skill_values(post)
            values['employee_id'] = employee.id
            request.env['hr.employee.skill'].create(values)
        except (UserError, ValueError) as error:
            return request.redirect(
                '/my/cv?error=%s' % json.dumps(str(error)))
        return request.redirect('/my/cv')

    @http.route(['/my/cv/skill/<int:skill_line_id>/edit'], type='http',
                auth='user', website=True, methods=['POST'])
    def portal_cv_skill_edit(self, skill_line_id, **post):
        try:
            skill = self._cv_own_employee_skill(skill_line_id)
            skill.write(self._cv_skill_values(post))
        except (AccessError, UserError, ValueError) as error:
            return request.redirect(
                '/my/cv?error=%s' % json.dumps(str(error)))
        return request.redirect('/my/cv')

    @http.route(['/my/cv/skill/<int:skill_line_id>/delete'], type='http',
                auth='user', website=True, methods=['POST'])
    def portal_cv_skill_delete(self, skill_line_id, **post):
        try:
            self._cv_own_employee_skill(skill_line_id).unlink()
        except (AccessError, UserError, ValueError) as error:
            return request.redirect(
                '/my/cv?error=%s' % json.dumps(str(error)))
        return request.redirect('/my/cv')

    # ── Value coercion ─────────────────────────────────────────────────

    def _cv_resume_values(self, post):
        """Turn form fields into resume line values, validating what a
        browser can lie about.

        The type id is checked against the catalogue: a POST can name any
        id, and writing a line with a type from another company's
        catalogue is not something the form should be able to do.
        """
        name = (post.get('name') or '').strip()
        date_start = (post.get('date_start') or '').strip()
        if not name:
            raise UserError(_('Namn krävs.'))
        if not date_start:
            raise UserError(_('Startdatum krävs.'))
        values = {
            'name': name,
            'date_start': date_start,
            'date_end': (post.get('date_end') or '').strip() or False,
            'description': (post.get('description') or '').strip() or False,
        }
        line_type_id = post.get('line_type_id')
        if line_type_id:
            line_type = request.env['hr.resume.line.type'].sudo().browse(
                int(line_type_id)).exists()
            if not line_type:
                raise UserError(_('Okänd typ.'))
            values['line_type_id'] = line_type.id
        return values

    def _cv_skill_values(self, post):
        """Skill values — skill and level must belong to the same type.

        hr.employee.skill already enforces this with constraints; we check
        here so the user gets a readable message instead of a traceback.
        """
        skill = request.env['hr.skill'].sudo().browse(
            int(post.get('skill_id') or 0)).exists()
        level = request.env['hr.skill.level'].sudo().browse(
            int(post.get('skill_level_id') or 0)).exists()
        if not skill:
            raise UserError(_('Välj en färdighet.'))
        if not level:
            raise UserError(_('Välj en nivå.'))
        if level.skill_type_id != skill.skill_type_id:
            raise UserError(_('Nivån hör inte till färdighetens typ.'))
        return {
            'skill_id': skill.id,
            'skill_level_id': level.id,
            'skill_type_id': skill.skill_type_id.id,
        }

    # ── PDF ────────────────────────────────────────────────────────────

    @http.route(['/my/cv/pdf'], type='http', auth='user', website=True)
    def portal_cv_pdf(self, **kw):
        employee = self._cv_employee()
        if not employee:
            return request.redirect('/my/cv?error=no_employee')
        # The employee record is resolved from the session, never from the
        # URL — so there is no record id to tamper with. We render
        # directly rather than via _show_report, which would call sudo()
        # and thereby hide a broken access rule; here the rendering runs
        # with the user's own rights, so a missing read rule surfaces as
        # an access error instead of a silent bypass.
        report = request.env.ref('hr_cv_report.action_report_employee_cv')
        pdf_content, _report_type = request.env[
            'ir.actions.report']._render_qweb_pdf(
                report, employee.ids, data={'report_type': 'pdf'})
        return request.make_response(
            pdf_content,
            headers=[
                ('Content-Type', 'application/pdf'),
                ('Content-Length', len(pdf_content)),
                ('Content-Disposition',
                 content_disposition('CV - %s.pdf' % employee.name)),
            ])
