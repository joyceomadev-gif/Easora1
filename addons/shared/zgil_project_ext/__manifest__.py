# -*- coding: utf-8 -*-
{
    "name": "ZGIL Project & CRM Controls",
    "version": "19.0.1.0.0",
    "category": "Services/Project",
    "summary": "Project numbering (PRJ-03), EAC cost (PRJ-25), Change Requests (PRJ-35), Closure gate (PRJ-39), and CRM BANT/Targets",
    "license": "LGPL-3",
    "author": "ZGIL",
    "depends": [
        "project",
        "sale_project",
        "web_timeline",
        "helpdesk_mgmt",
        "zgil_approval",
        "crm",
    ],
    "data": [
        "security/zgil_project_security.xml",
        "security/ir.model.access.csv",
        "data/ir_sequence_data.xml",
        "views/project_project_views.xml",
        "views/zgil_project_change_request_views.xml",
        "views/crm_lead_views.xml",
    ],
    "installable": True,
    "application": False,
}
