# PARKFLOW — Commercial Smart Parking Management SaaS

**PARKFLOW** is a production-oriented, multi-tenant Smart Parking Management SaaS platform built with **FastAPI**, **SQLAlchemy 2**, **PostgreSQL**, **Redis**, **Celery**, **WebSockets**, **React**, **TypeScript**, **Tailwind CSS**, and **Leaflet**.

## Key Capabilities
- **Multi-Tenant Architecture**: Strict `organization_id` isolation enforced at the dependency, service, and query levels.
- **8-Role RBAC**: Platform Super Admin, Parking Business Owner, Organization Admin, Location Manager, Finance Manager, Gate Operator, Security Staff, and Customer.
- **Booking Lifecycle & Anti-Double-Booking**: `AVAILABLE → HELD → PAYMENT_PENDING → RESERVED → OCCUPIED → COMPLETED` with PostgreSQL `FOR UPDATE` locking, `btree_gist` overlap exclusion constraint, and Celery Beat hold expiration.
- **Cryptographic QR Ticketing**: HMAC-signed, SHA-256-hashed opaque tokens with single-use entry, replay protection, and auditable `gate_access_logs`.
- **SSLCommerz Payment Abstraction**: Idempotent payment initiation, server-side validation, IPN webhook handling, and refund approval workflow.
- **Real-Time WebSockets & IoT Simulator**: Live occupancy & gate updates via WebSockets + Redis Pub/Sub, plus a Python hardware simulator (`hardware_simulator/simulator.py`).

## Documentation Index
- [Project Requirements](PROJECT_REQUIREMENTS.md)
- [System Architecture](SYSTEM_ARCHITECTURE.md)
- [Database Design](DATABASE_DESIGN.md)
- [Development Roadmap](DEVELOPMENT_ROADMAP.md)
- [Security Plan](SECURITY_PLAN.md)
- [Development Status](DEVELOPMENT_STATUS.md)
- [Installation Guide](INSTALLATION_GUIDE.md)
- [Deployment Guide](DEPLOYMENT_GUIDE.md)
- [Business Implementation](BUSINESS_IMPLEMENTATION.md)
- [API Documentation](API_DOCUMENTATION.md)
