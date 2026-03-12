-- =================================================================================
-- Скрипт для создания базы данных "ConstructionAccountingDB" в MS SQL Server
-- =================================================================================

-- Создаем базу данных, если она не существует
IF NOT EXISTS (SELECT * FROM sys.databases WHERE name = 'ConstructionAccountingDB')
BEGIN
    CREATE DATABASE ConstructionAccountingDB;
END
GO

-- Переключаемся на созданную базу данных
USE ConstructionAccountingDB;
GO

-- =================================================================================
-- 1. Таблица пользователей (Users)
-- =================================================================================
IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='Users' and xtype='U')
BEGIN
    CREATE TABLE Users (
        id INT PRIMARY KEY IDENTITY(1,1),
        username NVARCHAR(100) NOT NULL UNIQUE,
        password NVARCHAR(256) NOT NULL, -- Для хранения хеша SHA-256
        role NVARCHAR(50) NOT NULL
    );
    PRINT 'Таблица Users создана.';
END
GO

-- =================================================================================
-- 2. Таблица категорий материалов (Categories)
-- =================================================================================
IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='Categories' and xtype='U')
BEGIN
    CREATE TABLE Categories (
        id INT PRIMARY KEY IDENTITY(1,1),
        name NVARCHAR(100) NOT NULL UNIQUE
    );
    PRINT 'Таблица Categories создана.';
END
GO

-- =================================================================================
-- 3. Таблица материалов (Materials)
-- =================================================================================
IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='Materials' and xtype='U')
BEGIN
    CREATE TABLE Materials (
        id INT PRIMARY KEY IDENTITY(1,1),
        name NVARCHAR(255) NOT NULL,
        unit NVARCHAR(20) NOT NULL,
        category_id INT,
        min_stock INT DEFAULT 0,
        CONSTRAINT FK_Materials_Categories FOREIGN KEY (category_id) REFERENCES Categories(id)
    );
    PRINT 'Таблица Materials создана.';
END
GO

-- =================================================================================
-- 4. Таблица поставщиков (Suppliers)
-- =================================================================================
IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='Suppliers' and xtype='U')
BEGIN
    CREATE TABLE Suppliers (
        id INT PRIMARY KEY IDENTITY(1,1),
        name NVARCHAR(255) NOT NULL UNIQUE,
        contact_info NVARCHAR(MAX) NULL
    );
    PRINT 'Таблица Suppliers создана.';
END
GO

-- =================================================================================
-- 5. Таблица складов и объектов (Warehouses)
-- =================================================================================
IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='Warehouses' and xtype='U')
BEGIN
    CREATE TABLE Warehouses (
        id INT PRIMARY KEY IDENTITY(1,1),
        name NVARCHAR(255) NOT NULL,
        type NVARCHAR(50) NOT NULL -- 'Склад' или 'Объект'
    );
    PRINT 'Таблица Warehouses создана.';
END
GO

-- =================================================================================
-- 6. Таблица остатков (Stock)
-- Составной первичный ключ для уникальности пары "склад-материал"
-- =================================================================================
IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='Stock' and xtype='U')
BEGIN
    CREATE TABLE Stock (
        warehouse_id INT NOT NULL,
        material_id INT NOT NULL,
        quantity DECIMAL(18, 3) DEFAULT 0,
        PRIMARY KEY (warehouse_id, material_id),
        CONSTRAINT FK_Stock_Warehouses FOREIGN KEY (warehouse_id) REFERENCES Warehouses(id),
        CONSTRAINT FK_Stock_Materials FOREIGN KEY (material_id) REFERENCES Materials(id)
    );
    PRINT 'Таблица Stock создана.';
END
GO

-- =================================================================================
-- 7. Таблица документов (Documents)
-- =================================================================================
IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='Documents' and xtype='U')
BEGIN
    CREATE TABLE Documents (
        id INT PRIMARY KEY IDENTITY(1,1),
        doc_type NVARCHAR(50) NOT NULL, -- 'Поступление', 'Перемещение', 'Списание'
        date DATETIME2 DEFAULT GETDATE(),
        user_id INT,
        source_id INT NULL, -- Склад-источник (для перемещения/списания)
        target_id INT NULL, -- Склад-получатель (для поступления/перемещения)
        supplier_id INT NULL, -- Поставщик (для поступления)
        reason NVARCHAR(255) NULL, -- Причина (для списания)
        comment NVARCHAR(MAX) NULL,
        CONSTRAINT FK_Documents_Users FOREIGN KEY (user_id) REFERENCES Users(id),
        CONSTRAINT FK_Documents_SourceWarehouse FOREIGN KEY (source_id) REFERENCES Warehouses(id),
        CONSTRAINT FK_Documents_TargetWarehouse FOREIGN KEY (target_id) REFERENCES Warehouses(id),
        CONSTRAINT FK_Documents_Suppliers FOREIGN KEY (supplier_id) REFERENCES Suppliers(id)
    );
    PRINT 'Таблица Documents создана.';
END
GO

-- =================================================================================
-- 8. Таблица позиций в документах (DocItems)
-- =================================================================================
IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='DocItems' and xtype='U')
BEGIN
    CREATE TABLE DocItems (
        id INT PRIMARY KEY IDENTITY(1,1),
        doc_id INT NOT NULL,
        material_id INT NOT NULL,
        quantity DECIMAL(18, 3) NOT NULL,
        price DECIMAL(18, 2) DEFAULT 0, -- Цена за единицу (особенно важна для поступлений)
        CONSTRAINT FK_DocItems_Documents FOREIGN KEY (doc_id) REFERENCES Documents(id) ON DELETE CASCADE, -- Автоматическое удаление позиций при удалении документа
        CONSTRAINT FK_DocItems_Materials FOREIGN KEY (material_id) REFERENCES Materials(id)
    );
    PRINT 'Таблица DocItems создана.';
END
GO

PRINT '=================================================================================';
PRINT 'Создание базы данных и таблиц успешно завершено.';
PRINT '=================================================================================';
GO
