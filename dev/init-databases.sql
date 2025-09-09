CREATE USER core WITH PASSWORD 'dev-only-change-me';
CREATE DATABASE core OWNER core;
CREATE USER inventory WITH PASSWORD 'dev-only-change-me';
CREATE DATABASE inventory OWNER inventory;
CREATE USER shipping WITH PASSWORD 'dev-only-change-me';
CREATE DATABASE shipping OWNER shipping;
CREATE USER mailer WITH PASSWORD 'dev-only-change-me';
CREATE DATABASE mailer OWNER mailer;
